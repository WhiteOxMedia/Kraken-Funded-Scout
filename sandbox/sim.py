"""Fresh simulator on the sandbox's own minute bars. No trade is borrowed.

The engine is a rewrite of Book H's rules from paper_books.py (read only, never
imported):

  entry   a bar that rises >= 0.5% from its open, then a bar in the next two
          whose low touches the thrust bar's midpoint. Measured from the push
          bar's close.
  push    a set-up only becomes a trade once it is up $0.10 net. One that hits
          the stop before that is dropped, not booked.
  stop    H: -$1.50 net. The trail variants below replace it with a real trail
          and, optionally, a disaster floor at 1% / 2% / 3% below entry.
  trail   once armed, 0.30% under the high. H floors the trail at the entry
          price; the "trail only" variants here do NOT, so they have no stop
          except the disaster floor (or none at all).
  quick   the first bar after the push must close above entry plus the round
          trip, or the trade leaves at that close.
  clock   120 minutes.
  cost    flat 0.07% round trip, or 3x that in a thin hour with --stress.
  gate    H's line: 5% of the thin hour, half usable. A coin needs a $40,000
          thin hour to carry a $1,000 order.

Fill assumption kept from H's code: a stop fills at the stop level, not at a
gapped open. That flatters every stop and is reported as a limit, not fixed.

Usage:
    python sandbox/sim.py --window W1
    python sandbox/sim.py --window all            every window with a tape
    python sandbox/sim.py --window all --stress
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SB = Path(__file__).resolve().parent / "sandbox.db"
OUT = Path(__file__).resolve().parent
LIVE = Path.home() / "Workspace" / "kraken_scout" / "ohlcv_cache.db"
COST = 0.0007
PUSH_USD = 0.10
FLOOR = 0.0

H_COINS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "UNIUSD"]
ALL13 = H_COINS + ["AVAXUSD", "ADAUSD", "NEARUSD", "TAOUSD", "TRXUSD",
                   "BTCUSD", "ETHUSD", "ZECUSD"]

VARIANTS = {
    "a":     dict(stop_net=1.50, trail=0.003, goal=None, quick=True,
                  trail_floor_entry=True, clock=120),
    "aq":    dict(stop_net=1.50, trail=0.003, goal=None, quick=False,
                  trail_floor_entry=True, clock=120),   # a minus the first-minute exit
    "b0":    dict(stop_net=None, trail=0.003, goal=None, quick=False, clock=120),
    "b1":    dict(stop_net=None, trail=0.003, goal=None, quick=False, clock=120,
                  floor=0.01),
    "b2":    dict(stop_net=None, trail=0.003, goal=None, quick=False, clock=120,
                  floor=0.02),
    "b3":    dict(stop_net=None, trail=0.003, goal=None, quick=False, clock=120,
                  floor=0.03),
    "c":     dict(stop_x_cost=2.0, trail=None, goal="max5", quick=False, clock=120),
    "d":     dict(stop_net=1.50, trail=None, goal_x_cost=1.5, quick=False, clock=120),
    "e":     dict(stop_net=1.50, trail=None, goal=None, quick=False, fast=True,
                  clock=120),
    "f":     dict(stop_net=None, trail=None, goal="max5", quick=False, clock=120),
}

WINDOWS = {
    "W0": ("2026-08-13", "2026-08-20"),   # sandbox backfill, 13 coins, no gate
    "W1": ("2026-09-21", "2026-10-06"),
    "W2": ("2026-10-06", "2026-10-21"),
    "W3": ("2026-10-21", "2026-11-05"),
    "W4": ("2026-11-05", "2026-11-20"),
    "W5": ("2026-11-20", "2026-12-05"),
    "W6": ("2026-12-05", "2026-12-14"),
    "W7": ("2026-12-11", "2026-12-14"),   # all 43 pairs with a December minute tape
}


def dec_pairs(start, end):
    """Every pair that has a minute bar in the window."""
    if not LIVE.exists():
        return []
    con = sqlite3.connect(f"file:{LIVE.as_posix()}?mode=ro", uri=True)
    rows = con.execute("SELECT DISTINCT pair FROM ohlcv1m WHERE ts>=? AND ts<? "
                       "AND volume>0", (start, end)).fetchall()
    con.close()
    return sorted(r[0] for r in rows)


def bounds(wid):
    s, e = WINDOWS[wid]
    d0 = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    d1 = datetime.strptime(e, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    mid = d0 + (d1 - d0) / 2
    return int(d0.timestamp()), int(d1.timestamp()), int(mid.timestamp())


def load_bars(pairs, start, end):
    out = {p: [] for p in pairs}
    for path in (SB, LIVE):
        if not path.exists():
            continue
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=15)
        con.execute("PRAGMA query_only=1")
        try:
            rows = con.execute(
                f"SELECT pair, ts, open, high, low, close FROM ohlcv1m "
                f"WHERE ts>=? AND ts<? AND pair IN ({','.join('?' * len(pairs))}) "
                f"AND volume > 0", (start, end, *pairs)).fetchall()
        except sqlite3.Error:
            rows = []
        con.close()
        for pair, tsval, o, h, l, c in rows:
            if not (o > 0 and h >= l and l <= c <= h and l <= o <= h):
                continue
            out[pair].append((int(tsval) - int(tsval) % 60, float(o), float(h),
                              float(l), float(c)))
    for p in out:
        seen = {}
        for bar in out[p]:
            seen[bar[0]] = bar
        out[p] = [seen[k] for k in sorted(seen)]
    return out


def day_rows(bars, start, end):
    days = {}
    d = datetime.fromtimestamp(start, timezone.utc)
    stop = datetime.fromtimestamp(end, timezone.utc)
    while d < stop:
        lo, hi = int(d.timestamp()), int((d + timedelta(days=1)).timestamp())
        days[d.strftime("%Y-%m-%d")] = {
            p: sum(1 for b in bars[p] if lo <= b[0] < hi) for p in bars}
        d += timedelta(days=1)
    return days


def depth_gate(coins, days):
    con = sqlite3.connect(SB)
    rows = con.execute(
        "SELECT pair, hour_ts, turnover_usd FROM depth_hourly WHERE pair IN (%s)"
        % ",".join("?" * len(coins)), list(coins)).fetchall()
    con.close()
    series = {}
    for pair, hour, turn in rows:
        series.setdefault(pair, []).append((hour, turn))
    out = {}
    for pair in coins:
        vals = sorted(series.get(pair, []))
        per_day = {}
        for d in days:
            d0 = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            lo, hi = int((d0 - timedelta(days=1)).timestamp()), int(d0.timestamp())
            window = sorted(t for h, t in vals if lo <= h < hi)
            per_day[d] = (window[max(0, int(round(0.10 * (len(window) - 1))))]
                          if len(window) >= 24 else None)
        out[pair] = per_day
    return out, 0.05 * 0.5


def hourly_turnover(coins):
    con = sqlite3.connect(SB)
    rows = con.execute(
        "SELECT pair, hour_ts, turnover_usd FROM depth_hourly WHERE pair IN (%s)"
        % ",".join("?" * len(coins)), list(coins)).fetchall()
    con.close()
    per = {}
    for pair, hour, turn in rows:
        per.setdefault(pair, {})[hour] = turn
    median = {}
    for pair, hours in per.items():
        vals = sorted(hours.values())
        median[pair] = vals[len(vals) // 2] if vals else 0.0
    return per, median


def entries_for(bars, thrust=0.005):
    out = {p: [] for p in bars}
    for p, series in bars.items():
        for idx in range(len(series) - 2):
            ts, op, hi, lo, cl = series[idx]
            if op <= 0 or (cl - op) / op < thrust:
                continue
            mid = (hi + lo) / 2
            for j in (idx + 1, idx + 2):
                if j + 1 >= len(series):
                    break
                if series[j][3] <= mid:
                    out[p].append((series[j][0], series[j][4]))
                    break
    for p in out:
        out[p].sort()
    return out


def run_window(bars, entries, start, end, cfg, balance, gates=None,
               stress=None, gate_mult=0.025, slip=0.0, stake=None,
               cost_cap=0.0, stress_cost=True, harsh=False):
    cost = COST
    by_minute = {p: {b[0]: b for b in bars[p]} for p in bars}
    fills = {}
    for p, rows in entries.items():
        for push_ts, px in rows:
            fills.setdefault(push_ts, []).append((p, push_ts, px))
    trades = []
    pos = None
    cooldown = 0
    t = start
    while t < end:
        if pos is not None and t > pos["push_ts"]:
            bar = by_minute[pos["pair"]].get(t)
            if bar:
                ts, op, hi, lo, cl = bar
                exit_px = None
                cause = None
                pnl_now = (cl / pos["entry"] - 1) * pos["balance"] - pos["balance"] * pos["cost"]
                if not pos["pushed"]:
                    if pnl_now >= float(cfg.get("push_usd", PUSH_USD)):
                        pos["pushed"] = True
                    elif pos["stop_px"] is not None and lo <= pos["stop_px"]:
                        exit_px = pos["stop_px"]
                        cause = "disaster" if pos["stop_px"] < pos["entry"] else "trail"
                        if harsh:
                            exit_px = min(exit_px, cl)
                    # a set-up that never pushes is NOT dropped for free:
                    # it stays in, and the stop, the trail or the clock ends it.
                if exit_px is None and cfg.get("quick") and not pos["checked"]:
                    pos["checked"] = True
                    through = pos["stop_px"] is not None and lo <= pos["stop_px"]
                    if cl < pos["entry"] * (1 + pos["cost"]) and not through:
                        exit_px, cause = cl, "quickfail"
                if exit_px is None and cfg.get("fast") and cl <= pos["entry"]:
                    exit_px, cause = cl, "fast"
                if exit_px is None and pos["stop_px"] is not None:
                    if lo <= pos["stop_px"]:
                        exit_px = pos["stop_px"]
                        cause = "trail" if exit_px > pos["entry"] else (
                            "stop" if exit_px > pos["entry"] * (1 - 0.005) else "disaster")
                        if harsh:
                            exit_px = min(exit_px, cl)
                if exit_px is None and pos["target_px"] is not None and hi >= pos["target_px"]:
                    exit_px, cause = pos["target_px"], "goal"
                if exit_px is None and t - pos["push_ts"] >= cfg["clock"] * 60:
                    exit_px, cause = cl, "clock"
                if exit_px is None:
                    pos["hw"] = max(pos["hw"], hi)
                    if cfg.get("trail"):
                        w = cfg["trail"]
                        if cfg.get("arm_trail") and pos["pushed"]:
                            w = cfg["arm_trail"]
                        trail = pos["hw"] * (1 - w)
                        if cfg.get("trail_floor_entry"):
                            trail = max(trail, pos["entry"])
                        pos["stop_px"] = max(pos["stop_px"] or 0, trail) or None
                if exit_px is not None:
                    if slip:
                        s = slip
                        if stress is not None:
                            hour = t - t % 3600
                            turn = (stress[0].get(pos["pair"]) or {}).get(hour)
                            med = stress[1].get(pos["pair"]) or 0
                            if turn is not None and med and turn < med:
                                s = slip * 2
                        exit_px *= (1 - s)
                    net = (exit_px / pos["entry"] - 1) * pos["balance"] - pos["balance"] * pos["cost"]
                    balance += net
                    trades.append({"pair": pos["pair"], "exit_ts": t,
                                   "cause": cause, "net": round(net, 2),
                                   "balance": round(balance, 2),
                                   "cost": pos["cost"],
                                   "hold_min": round((t - pos["push_ts"]) / 60, 1)})
                    cooldown = t + 15 * 60
                    pos = None
                t += 60
                continue
        if pos is None and t >= cooldown:
            for p, push_ts, px in fills.get(t, ()):
                if pos is not None:
                    break
                if gates is not None:
                    day = datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")
                    thin = (gates[0].get(p) or {}).get(day)
                    if thin is not None and thin * gate_mult < (stake or balance):
                        continue
                c = cost
                s = 0.0
                thin = False
                if stress is not None:
                    hour = t - t % 3600
                    turn = (stress[0].get(p) or {}).get(hour)
                    med = stress[1].get(p) or 0
                    thin = bool(turn is not None and med and turn < med)
                    if thin and stress_cost:
                        c = cost * 3
                if slip:
                    s = slip * 2 if thin else slip
                    px = px * (1 + s)
                if cost_cap and (stake or balance) * (c + 2 * s) > cost_cap:
                    continue
                stop_px = None
                if cfg.get("stop_net"):
                    frac = cfg["stop_net"] / balance - c
                    stop_px = px * (1 - frac) if frac > 0 else None
                elif cfg.get("stop_x_cost"):
                    stop_px = px * (1 - cfg["stop_x_cost"] * c)
                elif cfg.get("floor"):
                    stop_px = px * (1 - cfg["floor"])
                target_px = None
                if cfg.get("goal") == "max5":
                    target_px = px * (1 + (max(1.0, 5.0 * c * balance) / balance + c))
                elif cfg.get("goal_x_cost"):
                    target_px = px * (1 + (cfg["goal_x_cost"] * c + c))
                pos = {"pair": p, "push_ts": push_ts, "entry": px,
                       "stop_px": stop_px, "target_px": target_px,                        "hw": px, "balance": stake or balance, "checked": False,
                       "pushed": False,
                       "cost": c}
        t += 60
    return trades


def stats(trades, start_balance):
    if not trades:
        return {"trades": 0, "net": 0.0, "win_rate": 0.0, "worst": 0.0,
                "loss_run": 0, "max_dd": 0.0, "end": round(start_balance, 2)}
    bal = start_balance
    peak = bal
    dd = 0.0
    run = longest = 0
    for t in trades:
        bal += t["net"]
        peak = max(peak, bal)
        dd = max(dd, peak - bal)
        if t["net"] <= 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    wins = sum(1 for t in trades if t["net"] > 0)
    return {"trades": len(trades), "net": round(bal - start_balance, 2),
            "win_rate": round(100 * wins / len(trades), 1),
            "worst": round(min(t["net"] for t in trades), 2),
            "loss_run": longest, "max_dd": round(dd, 2), "end": round(bal, 2)}


def tape_days(bars):
    have = set()
    for p, series in bars.items():
        for b in series:
            have.add(datetime.fromtimestamp(b[0], timezone.utc).strftime("%Y-%m-%d"))
    return sorted(have)


def run(tag, wid, coins, balance, stress=False, slip=0.0, stake=None):
    cfg = VARIANTS[tag]
    start, end, mid = bounds(wid)
    bars = load_bars(coins, start, end)
    days = tape_days(bars)
    if not days:
        return None
    entries = entries_for(bars)
    gates, gm = depth_gate(coins, days)
    stress_map = hourly_turnover(coins) if stress else None
    trades = run_window(bars, entries, start, end, cfg, balance,
                        (gates, gm), stress_map, gm, slip=slip, stake=stake)
    tune = [t for t in trades if t["exit_ts"] < mid]
    unseen = [t for t in trades if t["exit_ts"] >= mid]
    return {"window": wid, "variant": tag, "days": days,
            "all": stats(trades, balance),
            "tune": stats(tune, balance),
            "unseen": stats(unseen, tune[-1]["balance"] if tune else balance),
            "trades": trades}


def show(rows, label):
    print(f"\n{label}")
    print(f"{'var':<4}{'net':>9}{'n':>4}{'win%':>6}{'worst':>8}{'dd':>7}{'run':>4}"
          f"{'tune':>9}{'unseen':>9}{'n_un':>5}")
    for r in rows:
        a, tu, un = r["all"], r["tune"], r["unseen"]
        print(f"{r['variant']:<4}{a['net']:>9,.2f}{a['trades']:>4}{a['win_rate']:>6.1f}"
              f"{a['worst']:>8,.2f}{a['max_dd']:>7,.2f}{a['loss_run']:>4}"
              f"{tu['net']:>9,.2f}{un['net']:>9,.2f}{un['trades']:>5}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", default="W1")
    ap.add_argument("--variants", default="a,b0,b1,b2,b3,c,d,e,f")
    ap.add_argument("--coins", default="h")
    ap.add_argument("--stress", action="store_true")
    ap.add_argument("--continuous", action="store_true")
    ap.add_argument("--slip", type=float, default=0.0,
                    help="worse fill on entry and exit, e.g. 0.0002 = 0.02%%")
    ap.add_argument("--stake", type=float, default=0.0,
                    help="fixed stake in dollars; 0 = stake the whole balance")
    a = ap.parse_args()
    tags = [x.strip() for x in a.variants.split(",") if x.strip()]
    wids = list(WINDOWS) if a.window == "all" else [a.window]
    if a.coins == "h":
        coins = H_COINS
    elif a.coins == "dec":
        s, e, _ = bounds(wids[0])
        coins = dec_pairs(s, e)
    else:
        coins = ALL13
    out = {}
    for tag in tags:
        bal = 1000.0
        per = []
        for wid in wids:
            r = run(tag, wid, coins, bal, a.stress, slip=a.slip,
                    stake=(a.stake or None))
            if r is None:
                continue
            r["start_balance"] = bal
            per.append(r)
            if a.continuous:
                bal = r["all"]["end"]
        if not per:
            print(f"{tag}: no minute tape in any requested window")
            continue
        show(per, f"{tag}  ({len(coins)} coins"
                  f"{', thin spread' if a.stress else ''}"
                  f"{', slip %.2f%%' % (100 * a.slip) if a.slip else ''}"
                  f"{', stake $%.0f' % a.stake if a.stake else ''})")
        out[tag] = [{kk: vv for kk, vv in r.items() if kk != "trades"} for r in per]
        if a.continuous:
            total = stats([t for r in per for t in r["trades"]], 1000.0)
            print(f"     continuous from $1,000: net {total['net']:+,.2f} "
                  f"end {total['end']:,.2f} trades {total['trades']} "
                  f"dd {total['max_dd']:,.2f} run {total['loss_run']}")
    suffix = "_stress" if a.stress else ""
    (OUT / f"sim_{a.window}{suffix}.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
