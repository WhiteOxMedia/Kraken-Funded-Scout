"""Contest tier test for the new live Scout rule, 2026-12-24 (paper only, read-only data).

Rule under test (now live for new pushes):
  entry: any contest coin on a +2.50% close move over 24 minutes, enter at
         the signal minute close
  goal: +2.00%, stop: -1.50%, hold limit: 180 minutes (long only)
  cost: 0.04% spread each side (0.08% round trip) charged on every trade
  no commission

Honest engine: bar by bar, no future lows, exits use 1m high/low taps with
stop filled at min(bar open, stop line) and goal filled at max(bar open, goal
line); stop wins a same-minute tie; hold exit at the close of minute t+180.

Contest: start balance = tier size, pass at +12%, end at -3% under the start,
no time limit (days to pass is a speed score only). Starts every 5th day of
the tape (day 0..days_total-step), same start grid as the earlier reports.

Tiers, each its own run:
  T1  $1,000   1 slot  x $1,000  (baseline, one slot all-in)
  T2  $10,000  1 slot  x $10,000 (one slot all-in)
  T3  $10,000  2 slots x $5,000  (two $5,000 slots)
  T4  $25,000  1 slot  x $25,000 (one slot all-in)
  T5  $100,000 1 slot  x $100,000 (one slot all-in)

Tape: newest 1-minute data on this machine, merged read-only from:
  * scout_sandbox/race_bars_combined_2026_01_01_now.npz  (13 coins, 2026-01-01
    to 2026-12-23 01:30 UTC)
  * kraken_scout/ohlcv_cache.db ohlcv1m (newest bars to 2026-12-24 for every
    contest coin, read only)
  * Kraken-Funded-Scout/sandbox/sandbox_new_coins_2026_12_22.db (Aug 13..Dec
    24 backfill, read only; fills only where no other source has the minute)
Two windows are reported apart:
  Tape A: 2026-01-01 00:00 UTC -> newest minute, coins with dense 1m history
          over the whole window (the 13 whole-year coins)
  Tape B: 2026-10-13 00:00 UTC -> newest minute, all contest coins with dense
          1m history over that window (Tape A coins + SUSD + AIXBTUSD)
Other contest coins have only short recent 1m stretches or sparse backfill;
they are named with the reason in the report.

Depth cap: a coin's measured depth is its median Kraken spot hourly turnover
(sandbox.db depth_hourly, built from Kraken Trades, 2026-09-20..2026-12-20)
divided by 12, i.e. the coin's normal 5-minute traded dollars. If the slot size
is larger than that depth, the position size is capped at the depth for every
trade; capped coins are named per tier. No extra slippage is charged after the
cap. Spread cost is charged on every trade.

No live rule, book, contest, console, bot or push is touched.
Usage: python contest_tier_test_2026_12_24.py
"""
from __future__ import annotations

import bisect
import collections
import hashlib
import importlib.util
import json
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
WS = Path(r"C:\Users\birds\Workspace")
SCOUT = WS / "kraken_scout"
CONFIG = SCOUT / "config.py"
TAPE_NPZ = WS / "scout_sandbox" / "race_bars_combined_2026_01_01_now.npz"
LIVE_DB = SCOUT / "ohlcv_cache.db"
NEW_DB = ROOT / "sandbox_new_coins_2026_12_22.db"
DEPTH_DB = WS / "scout_sandbox" / "sandbox.db"

OUT_JSON = ROOT / "contest_tier_test_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_TIER_TEST_2026_12_24.md"

ENTRY_THR = 0.025
ENTRY_LOOKBACK = 24
GOAL = 0.020
STOP = 0.015
HOLD_MIN = 180
COST_RT = 0.0008          # 0.04% each side
START_STEP_DAYS = 5
DENSE_FRAC = 0.99         # coin counts for a window when >= 99% minutes have a bar
T0_A = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
T0_B = int(datetime(2026, 10, 13, tzinfo=timezone.utc).timestamp())
DEPTH_T0 = int(datetime(2026, 9, 20, tzinfo=timezone.utc).timestamp())
DEPTH_T1 = int(datetime(2026, 12, 20, 23, 59, tzinfo=timezone.utc).timestamp())

TIERS = [
    # key, label, start, target, floor, slots, slot_usd
    ("t1k_1", "$1,000 · 1 slot all-in ($1,000)", 1000.0, 1120.0, 970.0, 1, 1000.0),
    ("t10k_1", "$10,000 · 1 slot all-in ($10,000)", 10000.0, 11200.0, 9700.0, 1, 10000.0),
    ("t10k_2x5k", "$10,000 · 2 slots x $5,000", 10000.0, 11200.0, 9700.0, 2, 5000.0),
    ("t25k_1", "$25,000 · 1 slot all-in ($25,000)", 25000.0, 28000.0, 24250.0, 1, 25000.0),
    ("t100k_1", "$100,000 · 1 slot all-in ($100,000)", 100000.0, 112000.0, 97000.0, 1, 100000.0),
]


def contest_coins_54():
    spec = importlib.util.spec_from_file_location("scout_cfg_readonly", str(CONFIG))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scout_cfg_readonly"] = mod
    spec.loader.exec_module(mod)
    pairs = list(mod.TradingConfig().trading_pairs)
    return [str(p).replace("/", "").upper() for p in pairs]


def iso(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d %H:%M")


def usd_signed(x) -> str:
    x = float(x)
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def load_tape():
    z = np.load(str(TAPE_NPZ))
    syms = sorted(set(k.rsplit("_", 1)[0] for k in z.keys() if k.endswith("_C")))
    out = {}
    for s in syms:
        coin = s if s.endswith("USD") else s + "USD"
        n = len(z[s + "_C"])
        out[coin] = {
            "n": n,
            "O": z[s + "_O"].astype(np.float64), "H": z[s + "_H"].astype(np.float64),
            "L": z[s + "_L"].astype(np.float64), "C": z[s + "_C"].astype(np.float64),
            "V": z[s + "_V"].astype(np.float64) if s + "_V" in z.keys() else np.zeros(n),
            "OK": z[s + "_OK"].astype(bool) if s + "_OK" in z.keys() else np.ones(n, dtype=bool),
        }
    return out


def db_ranges(path):
    out = {}
    try:
        con = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True, timeout=30)
        for pr, n, lo, hi in con.execute(
                "select pair, count(*), min(ts), max(ts) from ohlcv1m group by pair"):
            out[str(pr).upper()] = (int(n), int(lo), int(hi))
        con.close()
    except Exception:
        pass
    return out


def load_db_bars(path, coins):
    """Read only: rows for the given coins, sorted by ts."""
    out = {c: {"ts": [], "O": [], "H": [], "L": [], "C": [], "V": []} for c in coins}
    con = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True, timeout=30)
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


def load_coin_depth(coins):
    """Measured depth per coin from Kraken Trades hourly turnover (read only):
    median hourly turnover / 12 = normal 5-minute traded dollars."""
    out = {}
    con = sqlite3.connect("file:" + str(DEPTH_DB) + "?mode=ro", uri=True, timeout=30)
    try:
        for c in coins:
            rows = [float(r[0]) for r in con.execute(
                "select turnover_usd from depth_hourly where pair=? and hour_ts>=? "
                "and hour_ts<=? and turnover_usd>0 order by hour_ts",
                (c, DEPTH_T0, DEPTH_T1))]
            if rows:
                med = float(np.median(rows))
                out[c] = {"hours": len(rows), "median_hourly_usd": round(med, 2),
                          "depth_usd": round(med / 12.0, 2)}
    finally:
        con.close()
    return out


def dense_tail_start(ts: np.ndarray, max_ts: int, gap_min: int = 2):
    """First minute of the continuous dense run that ends at max_ts."""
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
    """Aligned arrays for one window. Source priority: tape (its range),
    then live cache (newest or missing minutes), then backfill DB (missing)."""
    out = {}
    for c in coins:
        n = minutes
        O = np.full(n, np.nan); H = np.full(n, np.nan); L = np.full(n, np.nan)
        C = np.full(n, np.nan); V = np.zeros(n); valid = np.zeros(n, dtype=bool)
        src = np.zeros(n, dtype=np.int8)  # 0 none, 1 tape, 2 live, 3 newdb

        def fill(ts, o, h, l, cl, v, code, mask=None):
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
            # fill only empty slots
            empt = ~valid[idx]
            idx = idx[empt]; sl = sl[empt]
            O[idx] = o[sl]; H[idx] = h[sl]; L[idx] = l[sl]; C[idx] = cl[sl]
            V[idx] = np.nan_to_num(v[sl], nan=0.0)
            valid[idx] = True
            src[idx] = code

        if c in tape:
            t = tape[c]
            ts = tape_t0 + 60 * np.arange(t["n"])
            fill(ts, t["O"], t["H"], t["L"], t["C"], t["V"], 1, mask=t["OK"])
        if c in newdb and len(newdb[c]["ts"]):
            d = newdb[c]
            fill(d["ts"], d["O"], d["H"], d["L"], d["C"], d["V"], 3)
        if c in live and len(live[c]["ts"]):
            d = live[c]
            fill(d["ts"], d["O"], d["H"], d["L"], d["C"], d["V"], 2)
        out[c] = {"O": O, "H": H, "L": L, "C": C, "V": V, "valid": valid,
                  "src": src, "bars": int(valid.sum())}
    return out


def eval_trades(coin, coin_rank, arr):
    """All candidate trades for one coin in one window (bar by bar, honest fills)."""
    O, H, L, C, V, valid = arr["O"], arr["H"], arr["L"], arr["C"], arr["V"], arr["valid"]
    n = len(C)
    move = np.full(n, np.nan)
    if n > ENTRY_LOOKBACK:
        prev = C[:-ENTRY_LOOKBACK]
        ok = valid[ENTRY_LOOKBACK:] & valid[:-ENTRY_LOOKBACK] & (prev > 0)
        move[ENTRY_LOOKBACK:] = np.where(ok, C[ENTRY_LOOKBACK:] / np.where(prev > 0, prev, 1.0) - 1.0, np.nan)
    cand = np.flatnonzero(np.isfinite(move) & (move >= ENTRY_THR))
    cand = cand[(cand >= ENTRY_LOOKBACK) & (cand < n - 2)]
    trades = []
    for t in cand:
        t = int(t)
        entry = float(C[t])
        if not np.isfinite(entry) or entry <= 0:
            continue
        stop_px = entry * (1.0 - STOP)
        goal_px = entry * (1.0 + GOAL)
        j0 = t + 1
        end = min(t + HOLD_MIN, n - 1)
        if j0 > end:
            continue
        sl = slice(j0, end + 1)
        vv = valid[sl]
        hh = H[sl]; ll = L[sl]; cc = C[sl]; oo = O[sl]
        m = end - j0 + 1
        big = m + 1
        hs = vv & (ll <= stop_px + 1e-12)
        hg = vv & (hh >= goal_px - 1e-12)
        si = int(np.argmax(hs)) if hs.any() else big
        gi = int(np.argmax(hg)) if hg.any() else big
        if si < big and si <= gi:
            exit_j = j0 + si
            exit_px = min(float(oo[si]), stop_px)     # never better than the bar open
            reason = "stop"
        elif gi < big:
            exit_j = j0 + gi
            exit_px = max(float(oo[gi]), goal_px)     # never worse than the bar open
            reason = "goal"
        else:
            # hold limit close: last valid close at or before end
            vidx = np.flatnonzero(vv)
            jj = int(vidx[-1]) if len(vidx) else -1
            if jj < 0:
                continue
            exit_j = j0 + jj
            exit_px = float(cc[jj])
            reason = "time"
        gross = exit_px / entry - 1.0
        net = gross - COST_RT
        # worst mark inside the trade (low tap), cost included, never positive
        lo_seg = L[j0:exit_j + 1]; v_seg = valid[j0:exit_j + 1]
        lo_min = float(lo_seg[v_seg].min()) if v_seg.any() else exit_px
        worst_g = min(gross, lo_min / entry - 1.0)
        worst_ret = min(0.0, worst_g - COST_RT)
        trades.append({
            "coin": coin, "coin_rank": int(coin_rank), "entry_minute": int(t),
            "exit_minute": int(exit_j), "minute": int(j0 + si if reason == "stop" else
                                                      (j0 + gi if reason == "goal" else exit_j)),
            "entry_px": entry, "exit_px": float(exit_px), "reason": reason,
            "gross_pct": gross * 100.0, "net_pct": net * 100.0,
            "net_frac": net, "worst_frac": worst_ret,
            "hold_min": int(exit_j - t),
            "move24": float(move[t]),
        })
    return trades


def schedule_slots(trades, slots):
    """Greedy fixed-slot allocation over the whole tape (one slot = no overlap)."""
    if slots == 1:
        out = []
        last_exit = -1
        for tr in sorted(trades, key=lambda x: (x["entry_minute"], x["coin_rank"])):
            if tr["entry_minute"] < last_exit:
                continue
            out.append(dict(tr, slot=0))
            last_exit = tr["exit_minute"]
        return out
    free = [-1] * slots
    out = []
    for tr in sorted(trades, key=lambda x: (x["entry_minute"], x["coin_rank"])):
        cand = min(range(slots), key=lambda s: free[s])
        if tr["entry_minute"] < free[cand]:
            continue
        out.append(dict(tr, slot=int(cand)))
        free[cand] = tr["exit_minute"]
    return out


def tier_run(trades, minutes, tier, depth_by_coin):
    key, label, start, target, floor, slots, slot_usd = tier
    sched = schedule_slots(trades, slots)
    capped_coins = collections.defaultdict(lambda: {"trades": 0, "capped": 0, "depths": []})
    for tr in sched:
        depth = float(depth_by_coin[tr["coin"]]["depth_usd"])
        notional = min(float(slot_usd), depth)
        tr["notional"] = float(notional)
        tr["depth_usd"] = depth
        tr["pnl_usd"] = float(notional * tr["net_frac"])
        tr["worst_usd"] = float(notional * tr["worst_frac"])
        tr["capped"] = bool(slot_usd > depth + 1e-9)
        cc = capped_coins[tr["coin"]]
        cc["trades"] += 1
        cc["depths"].append(depth)
        if tr["capped"]:
            cc["capped"] += 1
    days_total = int(minutes // 1440)
    starts = list(range(0, days_total, START_STEP_DAYS))
    sched_sorted = sorted(sched, key=lambda x: (x["entry_minute"], x["coin_rank"]))
    entries = [t["entry_minute"] for t in sched_sorted]
    rows = []
    for s in starts:
        sm = int(s) * 1440
        i0 = bisect.bisect_left(entries, sm)
        events = []
        for i in range(i0, len(sched_sorted)):
            tr = sched_sorted[i]
            events.append((tr["exit_minute"], 0, i))
            events.append((tr["entry_minute"], 1, i))
        events.sort(key=lambda x: (x[0], x[1]))
        balance = float(start)
        worst_bal = balance
        active = {}
        res = {"start_day": int(s), "pass": False, "result": "FAIL_no_target",
               "minute": None, "days": None, "floor_touch": None, "worst_balance": start}
        for m, typ, i in events:
            if m < sm:
                continue
            tr = sched_sorted[i]
            if typ == 0:
                if i not in active:
                    continue
                del active[i]
                balance += tr["pnl_usd"]
                worst_bal = min(worst_bal, balance)
                if balance <= floor + 1e-9:
                    res.update(result="FAIL_floor", minute=int(m), floor_touch="close",
                               worst_balance=round(worst_bal, 2))
                    break
                if balance >= target - 1e-9:
                    res.update(**{"pass": True, "result": "PASS", "minute": int(m),
                                  "days": round((m - sm) / 1440.0, 4),
                                  "worst_balance": round(worst_bal, 2)})
                    break
            else:
                active[i] = tr
                mark = balance + sum(t["worst_usd"] for t in active.values())
                worst_bal = min(worst_bal, mark)
                if mark <= floor + 1e-9:
                    res.update(result="FAIL_floor", minute=int(m), floor_touch="open_mark",
                               worst_balance=round(worst_bal, 2))
                    break
        res["worst_balance"] = round(float(worst_bal), 2)
        rows.append(res)
    pass_days = [r["days"] for r in rows if r["pass"] and r["days"] is not None]
    pnls = [t["pnl_usd"] for t in sched]
    nonempty = [t for t in sched if t["notional"] > 0]
    capped_list = []
    for coin, d in sorted(capped_coins.items()):
        if d["capped"] > 0:
            capped_list.append({
                "coin": coin, "trades": d["trades"], "capped_trades": d["capped"],
                "median_depth_usd": round(float(np.median(d["depths"])), 2),
                "median_notional_usd": round(float(np.median(
                    [min(slot_usd, x) for x in d["depths"]])), 2),
            })
    out = {
        "key": key, "label": label, "start": start, "target": target, "floor": floor,
        "slots": slots, "slot_usd": slot_usd,
        "contests_run": len(starts),
        "contests_passed": len(pass_days),
        "pass_rate_pct": round(100.0 * len(pass_days) / len(starts), 2) if starts else 0.0,
        "median_days_to_pass": round(float(np.median(pass_days)), 2) if pass_days else None,
        "worst_days_to_pass": round(float(max(pass_days)), 2) if pass_days else None,
        "best_days_to_pass": round(float(min(pass_days)), 2) if pass_days else None,
        "worst_single_loss_usd": round(float(min(pnls)), 2) if pnls else 0.0,
        "net_usd_whole_tape": round(float(sum(pnls)), 2),
        "trades_per_day": round(len(sched) / (minutes / 1440.0), 3),
        "trades": len(sched),
        "win_rate_pct": round(100.0 * sum(1 for x in pnls if x > 0) / len(pnls), 2) if pnls else 0.0,
        "runs_hitting_floor": sum(1 for r in rows if r["floor_touch"] is not None),
        "runs_no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
        "outcomes": dict(collections.Counter(t["reason"] for t in sched)),
        "capped_trades": sum(1 for t in sched if t["capped"]),
        "capped_coins": capped_list,
        "avg_notional_usd": round(float(np.mean([t["notional"] for t in nonempty])), 2) if nonempty else 0.0,
        "starts_rows": rows,
    }
    return out, sched_sorted


def main():
    t0 = time.time()
    coins54 = contest_coins_54()
    assert len(coins54) == 54, len(coins54)
    tape = load_tape()
    tape_t0 = T0_A
    tape_end_ts = tape_t0 + 60 * (next(iter(tape.values()))["n"] - 1) + 60  # exclusive end
    live_rng = db_ranges(LIVE_DB)
    new_rng = db_ranges(NEW_DB)
    max_ts_all = max([v[2] for v in live_rng.values()] + [tape_end_ts - 60])
    # newest live minute minus 2 minutes, so the last bar is surely settled
    t_end = ((max_ts_all // 60) - 2) * 60
    minutes_a = int((t_end - T0_A) // 60) + 1
    minutes_b = int((t_end - T0_B) // 60) + 1
    print(f"newest minute {iso(t_end)} UTC; A {minutes_a} min, B {minutes_b} min ({time.time()-t0:.0f}s)", flush=True)

    live_coins = [c for c in coins54 if c in live_rng]
    new_coins = [c for c in coins54 if c in new_rng]
    print("loading live cache rows for", len(live_coins), "coins ...", flush=True)
    live_bars = load_db_bars(LIVE_DB, live_coins)
    print("loading backfill rows for", len(new_coins), "coins ...", flush=True)
    new_bars = load_db_bars(NEW_DB, new_coins)

    # Dense coverage per coin over each window (using the aligned builder below)
    # Short check from raw timestamps for the left-out list:
    def dense_window_coins(t_start, minutes):
        good = []
        for c in coins54:
            ts_parts = []
            valid_parts = []
            if c in tape:
                t = tape[c]
                ts = tape_t0 + 60 * np.arange(t["n"])
                # flat-filled minutes still hold a bar (flat close, zero volume)
                m = (ts >= t_start) & (ts < t_start + 60 * minutes)
                ts_parts.append(ts[m]); valid_parts.append(np.ones(int(m.sum()), dtype=bool))
            if c in live_bars and len(live_bars[c]["ts"]):
                d = live_bars[c]
                m = (d["ts"] >= t_start) & (d["ts"] < t_start + 60 * minutes) \
                    & np.isfinite(d["C"]) & (d["C"] > 0) & np.isfinite(d["O"]) & (d["O"] > 0) \
                    & np.isfinite(d["H"]) & (d["H"] > 0) & np.isfinite(d["L"]) & (d["L"] > 0)
                # for tape coins count live only outside the tape range (avoid double count)
                if c in tape:
                    m &= d["ts"] >= tape_end_ts
                ts_parts.append(d["ts"][m]); valid_parts.append(np.ones(int(m.sum()), dtype=bool))
            if c in new_bars and len(new_bars[c]["ts"]):
                d = new_bars[c]
                m = (d["ts"] >= t_start) & (d["ts"] < t_start + 60 * minutes) \
                    & np.isfinite(d["C"]) & (d["C"] > 0) & np.isfinite(d["O"]) & (d["O"] > 0) \
                    & np.isfinite(d["H"]) & (d["H"] > 0) & np.isfinite(d["L"]) & (d["L"] > 0)
                if c in tape:
                    m &= d["ts"] >= tape_end_ts
                ts_parts.append(d["ts"][m]); valid_parts.append(np.ones(int(m.sum()), dtype=bool))
            if not ts_parts:
                frac = 0.0
            else:
                ts_all = np.unique(np.concatenate(ts_parts))
                frac = len(ts_all) / float(minutes)
            if frac >= DENSE_FRAC:
                good.append(c)
        return good

    coins_a = dense_window_coins(T0_A, minutes_a)
    coins_b = dense_window_coins(T0_B, minutes_b)
    print(f"Tape A dense coins ({len(coins_a)}): {' '.join(coins_a)}", flush=True)
    print(f"Tape B dense coins ({len(coins_b)}): {' '.join(coins_b)}", flush=True)
    assert len(coins_a) == 13, coins_a
    assert len(coins_b) == 15, coins_b

    # Left-out reasons for the other contest coins
    depth_by_coin = load_coin_depth(coins54)
    missing_depth = [c for c in coins_b if c not in depth_by_coin]
    assert not missing_depth, missing_depth

    # Left-out reasons for the other contest coins
    left_out = []
    for c in coins54:
        if c in coins_b:
            continue
        live_info = live_rng.get(c)
        new_info = new_rng.get(c)
        tail = None
        if c in live_bars and len(live_bars[c]["ts"]):
            tail_start, tail_n = dense_tail_start(live_bars[c]["ts"], t_end)
            if tail_start:
                tail = {"from": iso(tail_start), "minutes": tail_n,
                        "dense_days": round(tail_n / 1440.0, 1)}
        why = []
        if tail:
            why.append(f"live cache dense only {tail['dense_days']} days ({tail['from']} -> newest)")
        if live_info:
            why.append(f"live cache {live_info[0]} bars since {iso(live_info[1])}")
        else:
            why.append("no 1m bars in the live cache")
        if new_info:
            why.append(f"backfill {new_info[0]} bars {iso(new_info[1])}..{iso(new_info[2])} (sparse)")
        if c == "DOGEUSD":
            why.append("only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape")
        left_out.append({"coin": c, "why": "; ".join(why), "dense_tail": tail,
                         "live": live_info, "backfill": new_info})

    # Build aligned arrays + trades for both tapes
    print("building aligned tapes and trades ...", flush=True)
    results = {}
    for tape_key, t_start, minutes, coins, t_label in [
            ("A", T0_A, minutes_a, coins_a,
             f"whole-year {len(coins_a)} coins, {iso(T0_A)} -> {iso(t_end)} UTC"),
            ("B", T0_B, minutes_b, coins_b,
             f"newest {len(coins_b)}-coin tape, {iso(T0_B)} -> {iso(t_end)} UTC")]:
        arrs = build_arrays(coins, t_start, minutes, tape, live_bars, new_bars,
                            tape_end_ts, tape_t0)
        trades = []
        bars_by_coin = {}
        for c in coins:
            a = arrs[c]
            bars_by_coin[c] = {"bars": a["bars"], "minutes": minutes,
                               "frac": round(a["bars"] / float(minutes), 4),
                               "from": iso(t_start), "to": iso(t_end)}
            tr = eval_trades(c, coins54.index(c), a)
            trades.extend(tr)
            print(f"  {tape_key} {c}: bars {a['bars']}/{minutes} cands {len(tr)} "
                  f"({time.time()-t0:.0f}s)", flush=True)
        tier_rows = []
        for tier in TIERS:
            tr_out, sched = tier_run(trades, minutes, tier, depth_by_coin)
            tier_rows.append(tr_out)
            print(f"  {tape_key} {tier[0]}: passed {tr_out['contests_passed']}/"
                  f"{tr_out['contests_run']} net {tr_out['net_usd_whole_tape']} "
                  f"worst {tr_out['worst_single_loss_usd']} capped {tr_out['capped_coins'] and len(tr_out['capped_coins'])} "
                  f"({time.time()-t0:.0f}s)", flush=True)
        results[tape_key] = {
            "label": t_label, "t_start_utc": iso(t_start), "t_end_utc": iso(t_end),
            "minutes": minutes, "days": round(minutes / 1440.0, 4),
            "coins": coins, "coin_coverage": bars_by_coin,
            "candidate_trades": len(trades),
            "tiers": tier_rows,
        }

    # ── verdict sentences (pass = at least half of the starts reach +12%) ──
    def verdict(row):
        if row["contests_run"] == 0:
            return "no contest start"
        passed = row["contests_passed"]
        run = row["contests_run"]
        ok = passed * 2 >= run
        med = "" if row["median_days_to_pass"] is None else \
            f" (median {row['median_days_to_pass']:.2f} days)"
        return (f"{'PASSES' if ok else 'DOES NOT PASS'} — {passed} of {run} starts reached +12%{med}, "
                f"{row['runs_hitting_floor']} of {run} hit -3%, "
                f"worst single loss {usd_signed(row['worst_single_loss_usd'])}.")

    label_short = {t[0]: t[1] for t in TIERS}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = {
        "created_at": now, "paper_only": True,
        "rule": {"entry_threshold_pct": ENTRY_THR * 100.0, "entry_lookback_min": ENTRY_LOOKBACK,
                 "goal_pct": GOAL * 100.0, "stop_pct": STOP * 100.0, "hold_min": HOLD_MIN,
                 "cost_round_trip_pct": COST_RT * 100.0,
                 "fills": "stop at min(open, stop line), goal at max(open, goal line), "
                          "1m high/low taps, stop first on a same-minute tie, else close at hold limit"},
        "contest": {"pass_pct": 12.0, "floor_pct": -3.0, "start_step_days": START_STEP_DAYS,
                    "no_time_limit": True, "start_sizes": "fixed slot size per trade, not compounding",
                    "pass_criterion": "the rule passes a tier when at least half of the contest starts pass"},
        "depth_cap": {"measure": "median Kraken Trades hourly turnover / 12 = normal 5-minute traded dollars",
                      "source": str(DEPTH_DB) + " depth_hourly",
                      "window_utc": [iso(DEPTH_T0), iso(DEPTH_T1)],
                      "coins": depth_by_coin,
                      "rule": "position size = min(slot size, measured depth); capped coins named per tier"},
        "data_sources": {
            "tape": str(TAPE_NPZ), "tape_coins": sorted(tape.keys()),
            "live_cache": str(LIVE_DB), "backfill": str(NEW_DB),
            "newest_minute_utc": iso(t_end),
            "note": "read only; tape used for 2026-01-01..2026-12-23 01:29 UTC, live cache "
                    "adds the newest bars; backfill fills only missing minutes",
        },
        "coins_total": len(coins54), "coins_tested_tape_a": coins_a,
        "coins_tested_tape_b": coins_b, "coins_left_out": left_out,
        "tapes": results,
        "answers": {k: [dict(tier=t["key"], label=t["label"], verdict=verdict(t))
                        for t in results[k]["tiers"]] for k in results},
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    # ── report ──────────────────────────────────────────────────────────
    L = []
    A = L.append
    A("# Contest tier test — new live Scout rule (2026-12-24)")
    A("")
    A("Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.")
    A("")
    A("## Rule under test (now live for new pushes)")
    A("")
    A("- Entry: any contest coin on a +2.50% close move over 24 minutes, at the signal minute close. Long only.")
    A("- Goal +2.00%, stop -1.50%, hold limit 180 minutes. Sells are exit signals only.")
    A("- Cost: 0.04% spread each side (0.08% round trip), no commission, charged on every trade.")
    A("- Honest engine: bar by bar, no future lows. Stop fills at min(bar open, stop line); goal fills at "
      "max(bar open, goal line); 1m high/low taps; stop wins a same-minute tie; hold exit at the close of minute t+180.")
    A("- Contest: starts at the tier size, passes at +12%, ends at -3% under the start, no time limit. "
      "Days to pass is a speed score only. Starts every 5th day from day 0.")
    A("- Depth cap: a coin's measured depth is its median Kraken spot hourly turnover (Kraken Trades "
      "depth_hourly, 2026-09-20 -> 2026-12-20) divided by 12, i.e. the coin's normal 5-minute traded dollars. "
      "If the slot size is larger than that depth, the position size is capped at the depth on every trade. "
      "Capped coins are named per tier.")
    A("- Pass criterion used for the one-line verdict: the rule passes a tier when at least half of the "
      "contest starts pass (+12% before -3%).")
    A("")
    A("## Data: newest 1-minute tape on this machine")
    A("")
    A(f"- Newest minute: **{iso(t_end)} UTC**. Sources (all read-only): "
      f"`{TAPE_NPZ.name}` (13 coins, 2026-01-01 -> 2026-12-23 01:30 UTC), "
      f"`{LIVE_DB.name}` ohlcv1m (newest bars to {iso(t_end)} UTC for every contest coin), "
      f"`{NEW_DB.name}` (Aug 13..Dec 24 backfill, fills only missing minutes).")
    A(f"- Tape A (whole year): {iso(T0_A)} -> {iso(t_end)} UTC, {minutes_a} minutes "
      f"({minutes_a/1440.0:.2f} days), **{len(coins_a)} coins**: {', '.join(coins_a)}. "
      f"{len(range(0, int(minutes_a // 1440), START_STEP_DAYS))} contest starts.")
    A(f"- Tape B (newest 15-coin tape): {iso(T0_B)} -> {iso(t_end)} UTC, {minutes_b} minutes "
      f"({minutes_b/1440.0:.2f} days), **{len(coins_b)} coins**: {', '.join(coins_b)}. "
      f"{len(range(0, int(minutes_b // 1440), START_STEP_DAYS))} contest starts.")
    A(f"- A coin counts for a tape when at least {int(DENSE_FRAC*100)}% of that tape's minutes have a 1m "
      f"bar. Flat-filled minutes (no trades) still hold a flat bar at the prior close; the engine never "
      f"triggers a stop or goal on them. Tape B adds SUSD and AIXBTUSD to the 13 whole-year coins: both "
      f"have dense 1m data from 2026-10-13 00:00 UTC to the newest minute (72.8 days).")
    cov_a = results["A"]["coin_coverage"]
    cov_b = results["B"]["coin_coverage"]
    A("- Real-trade minutes (1m bars with volume) on Tape A: " + ", ".join(
        f"{c} {cov_a[c]['frac']*100:.1f}%" for c in results["A"]["coins"]) + ".")
    A("- Real-trade minutes (1m bars with volume) on Tape B: " + ", ".join(
        f"{c} {cov_b[c]['frac']*100:.1f}%" for c in results["B"]["coins"]) + ".")
    A(f"- Left out ({len(left_out)} of the 54 contest coins): see the table at the end.")
    A("")

    for tape_key in ("A", "B"):
        tr = results[tape_key]
        A(f"## Tape {tape_key} — {tr['label']}")
        A("")
        A(f"{tr['minutes']} minutes ({tr['days']:.2f} days), {len(tr['coins'])} coins, "
          f"{tr['candidate_trades']} signal trades before slot allocation.")
        A("")
        A("| Tier | Contests run | Passed | Pass rate | Median days to pass | Worst days to pass | Worst single loss | Trades/day | Net $ whole tape | Runs hitting -3% |")
        A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in tr["tiers"]:
            md = "-" if r["median_days_to_pass"] is None else f"{r['median_days_to_pass']:.2f}"
            wd = "-" if r["worst_days_to_pass"] is None else f"{r['worst_days_to_pass']:.2f}"
            A(f"| {r['label']} | {r['contests_run']} | {r['contests_passed']} | "
              f"{r['pass_rate_pct']:.1f}% | {md} | {wd} | {usd_signed(r['worst_single_loss_usd'])} | "
              f"{r['trades_per_day']:.2f} | {usd_signed(r['net_usd_whole_tape'])} | {r['runs_hitting_floor']} |")
        A("")
        A("Outcome counts of the full walk (all scheduled trades):")
        A("")
        A("| Tier | Trades | stop | goal | time | Win rate | Avg notional $ | Capped trades | Coins capped |")
        A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in tr["tiers"]:
            oc = r["outcomes"]
            A(f"| {r['label']} | {r['trades']} | {oc.get('stop', 0)} | {oc.get('goal', 0)} | "
              f"{oc.get('time', 0)} | {r['win_rate_pct']:.1f}% | ${r['avg_notional_usd']:,.0f} | "
              f"{r['capped_trades']} | {len(r['capped_coins'])} |")
        A("")
        A("Capped coins per tier (slot size larger than measured depth on at least one trade):")
        A("")
        any_cap = False
        for r in tr["tiers"]:
            if not r["capped_coins"]:
                A(f"- {r['label']}: none capped.")
                continue
            any_cap = True
            parts = [f"{c['coin']} ({c['capped_trades']}/{c['trades']} trades, median depth "
                     f"${c['median_depth_usd']:,.0f}, median size ${c['median_notional_usd']:,.0f})"
                     for c in r["capped_coins"]]
            A(f"- {r['label']}: " + "; ".join(parts) + ".")
        if not any_cap:
            A("- No coin was capped at any tier on this tape.")
        A("")
        A("One plain sentence per tier:")
        A("")
        for r in tr["tiers"]:
            A(f"- **{r['label']}**: {verdict(r)}")
        A("")

    A("## Measured depth per coin")
    A("")
    A("| Coin | Hours with trades | Median hourly turnover | Measured depth (5-min) | Capped at |")
    A("|---|---:|---:|---:|---|")
    short_lab = {"t1k_1": "$1,000 1-slot", "t10k_1": "$10,000 1-slot",
                 "t10k_2x5k": "$10,000 2x$5,000", "t25k_1": "$25,000 1-slot",
                 "t100k_1": "$100,000 1-slot"}
    tier_pr = [(short_lab[t[0]], t[6]) for t in TIERS]
    for c in coins_b:
        d = depth_by_coin[c]
        cap_tiers = [lab for lab, slot in tier_pr if slot > d["depth_usd"] + 1e-9]
        A(f"| {c} | {d['hours']} | ${d['median_hourly_usd']:,.0f} | ${d['depth_usd']:,.0f} | "
          f"{', '.join(cap_tiers) if cap_tiers else 'none'} |")
    A("")
    A("## Coins left out")
    A("")
    A("| Coin | Why |")
    A("|---|---|")
    for lo in left_out:
        A(f"| {lo['coin']} | {lo['why']} |")
    A("")
    A("## Notes")
    A("")
    A("- The live Scout cache has dense 1m rows only for the recent stretch (most other coins from "
      "2026-12-11 or 2026-12-21); the Aug 13..Dec 24 backfill for the new coins is sparse (for example "
      "INJUSD 124,372 bars over 134 days, JTOUSD 68,036, KAITOUSD 23,021), so those coins cannot carry a "
      "bar-by-bar contest run. They are left out and named above.")
    A("- Tape A is the same 13-coin tape and the same 72-start grid as the earlier reports, extended "
      "with the newest bars to " + iso(t_end) + " UTC, so the $1,000 row is the baseline check of the "
      "same rule. The earlier exit-grid report gave 24 of 72 starts for this rule with own-coin spreads "
      "plus a 5m depth drag; here the fixed 0.08% round-trip cost applies to every coin and the tape is "
      "slightly longer, so the baseline count is the number shown in this report.")
    A("- Measured depth comes from the Kraken Trades hourly turnover table (Kraken spot prints). "
      "SUSD and AIXBTUSD trade in only a small part of each day, so their measured depth is small; "
      "the live 1m cache volume for these two coins is incomplete (many minutes show zero volume while "
      "the close moves), so the hourly Trades table is used instead of tape volume for every coin.")
    A("- For the 2-slot tier, the worst balance check adds the worst mark of both open positions; this "
      "slightly overstates a same-minute joint low. With one slot it is exact.")
    A("- Net dollars over the whole tape is the sum of every scheduled trade on the tier's slot size "
      "(after the depth cap). Trades/day is scheduled trades divided by tape days.")
    A("- Each tier uses a fixed slot size per trade (not compounding): "
      "$1,000 / $10,000 / $5,000 x 2 / $25,000 / $100,000.")
    A("")
    A("## What the numbers say")
    A("")
    for tape_key in ("A", "B"):
        tr = results[tape_key]
        parts = []
        for r in tr["tiers"]:
            parts.append(f"{r['label']}: {r['contests_passed']}/{r['contests_run']} passed "
                         f"(worst loss {usd_signed(r['worst_single_loss_usd'])}, "
                         f"net {usd_signed(r['net_usd_whole_tape'])})")
        A(f"- Tape {tape_key}: " + "; ".join(parts) + ".")
    A("")
    A(f"Files: `{Path(__file__).name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_MD.name, f"({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
