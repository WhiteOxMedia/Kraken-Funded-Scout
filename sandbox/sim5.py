"""Same rules on the 5-minute tape. Different bar length - never mix with minute results.

Source file: ~/Workspace/kraken_scout/scratch/kraken_5m_long_183d.json
It says so in its own header: prices from Kraken FUTURES charts, volume is
"kraken spot 1h/12". So prices are perpetual-swap prices, not spot, and the
volume is an hourly figure cut into twelve equal pieces.

Rules (same as sandbox/sim.py where a 5-minute bar allows it):
  entry   a bar that rises >= 0.5% from its open, then a bar in the next two
          whose low touches the thrust bar's midpoint. Entry at the push close.
  push    the set-up must be up $0.10 net before it counts.
  clock   120 minutes = 24 bars.
  cost    flat 0.07% round trip.
  a       H: net stop -$1.50, trail 0.30% floored at entry.
  b0      trail only, 0.30% under the high, no floor.
  b1/b3   trail only plus a 1% / 3% floor below entry.

Rules that a 5-minute bar cannot support, and what I did:
  - the first-minute exit: there is no first minute. Dropped in every variant.
    (On the minute tape it never fired, so this costs nothing.)
  - "within two bars" of the pullback is 10 minutes, not 2.
  - a trail touch is seen once per 5 minutes, up to 5 minutes late, and is
    priced at the trail level. That is more optimistic than the minute runs.
  - the depth gate and the thin-hour stress are not used: there is no depth
    history before 13 Aug and this volume figure cannot say which hour was thin.

Usage:
    python sandbox/sim5.py --check
    python sandbox/sim5.py --months 6,7,8,9,10,11 --variants a,b0,b1,b3
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SRC = Path.home() / "Workspace" / "kraken_scout" / "scratch" / "kraken_5m_long_183d.json"
OUT = Path(__file__).resolve().parent
COST = 0.0007
PUSH_USD = 0.10
STEP = 300

H_COINS = ["XRP", "SOL", "HYPE", "SUI", "UNI"]
C13 = H_COINS + ["AVAX", "ADA", "NEAR", "TAO", "TRX", "BTC", "ETH", "ZEC"]

VARIANTS = {
    "a":  dict(stop_net=1.50, trail=0.003, trail_floor_entry=True, clock=120),
    "b0": dict(trail=0.003, clock=120),
    "b1": dict(trail=0.003, floor=0.01, clock=120),
    "b3": dict(trail=0.003, floor=0.03, clock=120),
}
MONTH_NAMES = {5: "May", 6: "Jun", 7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct",
               11: "Nov"}


def load(path=SRC, coins=None):
    d = json.loads(Path(path).read_text())
    pairs = d["pairs"]
    keep = coins or list(pairs)
    bars = {}
    for c in keep:
        raw = pairs.get(c)
        if not raw:
            continue
        clean = {}
        for ts, o, h, l, cl, v in raw:
            ts = int(ts) - int(ts) % STEP
            if not (o > 0 and h >= l and l <= cl <= h and l <= o <= h):
                continue
            clean[ts] = (ts, float(o), float(h), float(l), float(cl), float(v))
        bars[c] = [clean[k] for k in sorted(clean)]
    return d, bars


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc)


def check(d, bars):
    print("=== HEADER ===")
    print(f"interval {d['interval']}m  days requested {d['requested_days']}")
    print(f"start {utc(d['start'])}  end {utc(d['end'])}")
    print(f"fetched {utc(int(d['fetched_at']))}")
    print(f"source: {d['source']}")
    print(f"coins in file: {len(d['pairs'])}")

    print("\n=== BARS PER COIN ===")
    print(f"{'coin':<7}{'bars':>7}{'first':>18}{'last':>18}{'days':>6}"
          f"{'fill%':>7}{'gaps':>6}{'maxgap_h':>9}")
    tot = 0
    for c, rows in sorted(bars.items()):
        if not rows:
            print(f"{c:<7}{0:>7}")
            continue
        span = rows[-1][0] - rows[0][0]
        expect = span // STEP + 1
        gaps = []
        for a, b in zip(rows, rows[1:]):
            if b[0] - a[0] > STEP:
                gaps.append((b[0] - a[0], a[0]))
        mx = max([g for g, _ in gaps], default=0) / 3600
        tot += len(rows)
        print(f"{c:<7}{len(rows):>7}{str(utc(rows[0][0]))[:16]:>18}"
              f"{str(utc(rows[-1][0]))[:16]:>18}{span / 86400:>6.1f}"
              f"{100 * len(rows) / expect:>7.1f}{len(gaps):>6}{mx:>9.1f}")
    print(f"total bars {tot:,}")

    # where are the gaps
    allts = sorted({r[0] for rows in bars.values() for r in rows})
    holes = [(b - a, a) for a, b in zip(allts, allts[1:]) if b - a > STEP]
    holes.sort(reverse=True)
    print(f"tape-wide holes longer than 5m: {len(holes)}")
    for gap, at in holes[:6]:
        print(f"   {gap / 3600:6.1f} h starting {utc(at)}")

    # volume: is it the same inside each hour?
    print("\n=== VOLUME (real or a stand-in?) ===")
    for c in ("BTC", "HYPE", "TRX", "SUI"):
        rows = bars.get(c) or []
        if not rows:
            continue
        per_hour = {}
        for r in rows:
            per_hour.setdefault(r[0] // 3600, set()).add(round(r[5], 10))
        flat = sum(1 for v in per_hour.values() if len(v) == 1)
        zero = sum(1 for r in rows if r[5] <= 0)
        print(f"{c:<5} hours {len(per_hour):,}  hours with one flat volume: {flat:,}"
              f" ({100 * flat / max(1, len(per_hour)):.0f}%)  zero-volume bars {zero}"
              f"  distinct volumes {len({r[5] for r in rows}):,}")

    # price agreement with the live spot cache
    live = Path.home() / "Workspace" / "kraken_scout" / "ohlcv_cache.db"
    print("\n=== PRICE vs LIVE SPOT CACHE (1 day bars) ===")
    if not live.exists():
        print("no live cache")
        return
    con = sqlite3.connect(f"file:{live.as_posix()}?mode=ro", uri=True)
    tabs = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")]
    tab = "ohlcv" if "ohlcv" in tabs else (tabs[0] if tabs else None)
    if not tab:
        print("no table")
        con.close()
        return
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({tab})")]
    print(f"table {tab} cols {cols}")
    if not {"pair", "ts", "close"} <= set(cols):
        print("schema not understood")
        con.close()
        return
    icol = "interval" if "interval" in cols else None
    lo = 1790000000000   # 2026-09-21, the start of the live 1m cache
    hi = 1794000000000   # 2026-11-07
    for c in ("BTC", "XRP", "SOL", "SUI", "HYPE"):
        rows = bars.get(c) or []
        if not rows:
            continue
        q = (f"SELECT ts, close FROM {tab} WHERE pair=? AND ts>=? AND ts<?")
        spot = {}
        for name in (c + "/USD", c + "USD", c + "/USDT"):
            spot = {int(t) // 1000: cl for t, cl in
                    con.execute(q, [name, lo, hi]).fetchall()}
            if spot:
                break
        if not spot:
            print(f"{c:<5} no spot bars to compare")
            continue
        diffs = []
        for r in rows:
            s = spot.get(r[0])
            if s and s > 0:
                diffs.append(100 * (r[4] / s - 1))
        if not diffs:
            print(f"{c:<5} no overlapping minutes")
            continue
        diffs.sort()
        n = len(diffs)
        print(f"{c:<5} {n:,} matched minutes  median {diffs[n // 2]:+.3f}%"
              f"  p05 {diffs[int(0.05 * n)]:+.3f}%  p95 {diffs[int(0.95 * n)]:+.3f}%"
              f"  exact-match {100 * sum(1 for x in diffs if abs(x) < 0.0005) / n:.1f}%")
    con.close()


def entries_for(bars, thrust=0.005):
    out = {p: [] for p in bars}
    for p, series in bars.items():
        for idx in range(len(series) - 2):
            ts, op, hi, lo, cl = series[idx][:5]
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


def run_window(bars, entries, start, end, cfg, balance, flat=None, harsh=False,
               slip=0.0, gates=None, gate_mult=0.025, stress=None,
               cost_cap=0.0, stress_cost=True):
    by = {p: {b[0]: b for b in bars[p]} for p in bars}
    fills = {}
    for p, rows in entries.items():
        for push_ts, px in rows:
            fills.setdefault(push_ts, []).append((p, push_ts, px))
    trades, pos, cooldown, t = [], None, 0, start
    while t < end:
        if pos is not None and t > pos["push_ts"]:
            bar = by[pos["pair"]].get(t)
            if bar:
                ts, op, hi, lo, cl = bar[:5]
                exit_px = cause = None
                pnl = (cl / pos["entry"] - 1) * pos["balance"] - pos["balance"] * pos["cost"]
                if not pos["pushed"]:
                    if pnl >= float(cfg.get("push_usd", PUSH_USD)):
                        pos["pushed"] = True
                    elif pos["stop_px"] is not None and lo <= pos["stop_px"]:
                        exit_px = pos["stop_px"]
                        cause = "disaster" if pos["stop_px"] < pos["entry"] else "trail"
                        if harsh:
                            exit_px = min(exit_px, cl)
                    # a set-up that never pushes is NOT dropped for free:
                    # it stays in, and the trail or the clock ends it.
                if exit_px is None and pos["stop_px"] is not None and lo <= pos["stop_px"]:
                    exit_px = pos["stop_px"]
                    cause = "trail" if exit_px > pos["entry"] else (
                        "stop" if exit_px > pos["entry"] * 0.995 else "disaster")
                    if harsh:
                        exit_px = min(exit_px, cl)
                if exit_px is None and t - pos["push_ts"] >= cfg["clock"] * 60:
                    exit_px, cause = cl, "clock"
                if exit_px is None:
                    pos["hw"] = max(pos["hw"], hi)
                    if cfg.get("trail"):
                        w = cfg["trail"]
                        if cfg.get("arm_trail") and pos["pushed"]:
                            w = cfg["arm_trail"]
                        tr = pos["hw"] * (1 - w)
                        if cfg.get("trail_floor_entry"):
                            tr = max(tr, pos["entry"])
                        pos["stop_px"] = max(pos["stop_px"] or 0, tr) or None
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
                    trades.append({"pair": pos["pair"], "exit_ts": t, "cause": cause,
                                   "net": round(net, 2), "balance": round(balance, 2),
                                   "hold_min": (t - pos["push_ts"]) / 60})
                    cooldown = t + 15 * 60
                    pos = None
                t += STEP
                continue
        if pos is None and t >= cooldown:
            for p, push_ts, px in fills.get(t, ()):
                if pos is not None:
                    break
                if gates is not None:
                    day = utc(t).strftime("%Y-%m-%d")
                    thin = (gates[0].get(p) or {}).get(day)
                    if thin is not None and thin * gate_mult < (flat or balance):
                        continue
                c = COST
                s = 0.0
                thin = False
                if stress is not None:
                    hour = t - t % 3600
                    turn = (stress[0].get(p) or {}).get(hour)
                    med = stress[1].get(p) or 0
                    thin = bool(turn is not None and med and turn < med)
                    if thin and stress_cost:
                        c = COST * 3
                if slip:
                    s = slip * 2 if thin else slip
                    px = px * (1 + s)
                if cost_cap and (flat or balance) * (c + 2 * s) > cost_cap:
                    continue
                stop_px = None
                if cfg.get("stop_net"):
                    frac = cfg["stop_net"] / balance - c
                    stop_px = px * (1 - frac) if frac > 0 else None
                elif cfg.get("floor"):
                    stop_px = px * (1 - cfg["floor"])
                pos = {"pair": p, "push_ts": push_ts, "entry": px, "stop_px": stop_px,
                       "hw": px, "balance": flat or balance, "pushed": False,
                       "cost": c}
        t += STEP
    return trades


def stats(trades, start_balance):
    if not trades:
        return {"trades": 0, "net": 0.0, "win_rate": 0.0, "worst": 0.0,
                "loss_run": 0, "max_dd": 0.0, "end": round(start_balance, 2)}
    bal = peak = start_balance
    dd = 0.0
    run = longest = 0
    for x in trades:
        bal += x["net"]
        peak = max(peak, bal)
        dd = max(dd, peak - bal)
        if x["net"] <= 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    wins = sum(1 for x in trades if x["net"] > 0)
    return {"trades": len(trades), "net": round(bal - start_balance, 2),
            "win_rate": round(100 * wins / len(trades), 1),
            "worst": round(min(x["net"] for x in trades), 2),
            "loss_run": longest, "max_dd": round(dd, 2), "end": round(bal, 2)}


def month_bounds(year, month):
    d0 = datetime(year, month, 1, tzinfo=timezone.utc)
    d1 = (datetime(year + 1, 1, 1, tzinfo=timezone.utc) if month == 12
          else datetime(year, month + 1, 1, tzinfo=timezone.utc))
    a, b = int(d0.timestamp()), int(d1.timestamp())
    return a, b, (a + b) // 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--months", default="6,7,8,9,10,11")
    ap.add_argument("--variants", default="a,b0,b1,b3")
    ap.add_argument("--coins", default="13")
    ap.add_argument("--flat", type=float, default=1000.0,
                    help="stake per trade in dollars; 0 = compound the balance")
    ap.add_argument("--slip", type=float, default=0.0,
                    help="worse fill on entry and exit, e.g. 0.0002 = 0.02%%")
    ap.add_argument("--harsh", action="store_true",
                    help="price a stop hit at min(stop, close), not the stop level")
    a = ap.parse_args()
    coins = H_COINS if a.coins == "h" else C13
    d, bars = load(coins=coins)
    if a.check:
        check(d, bars)
        return

    entries = entries_for(bars)
    months = [int(x) for x in a.months.split(",")]
    tags = [x.strip() for x in a.variants.split(",") if x.strip()]
    report = {}
    for tag in tags:
        cfg = VARIANTS[tag]
        bal = 1000.0
        rows = []
        allt = []
        for m in months:
            s, e, mid = month_bounds(2026, m)
            tr = run_window(bars, entries, s, e, cfg, bal,
                            flat=(a.flat or None), harsh=a.harsh, slip=a.slip)
            allt += tr
            bal = bal + stats(tr, 0.0)["net"]
            tune = [x for x in tr if x["exit_ts"] < mid]
            unseen = [x for x in tr if x["exit_ts"] >= mid]
            rows.append({"m": m, "all": stats(tr, 0.0), "tune": stats(tune, 0.0),
                         "unseen": stats(unseen, 0.0)})
        print(f"\n{tag}  5m bars, {len(coins)} coins, one continuous balance,"
              f" stake ${a.flat:,.0f}{', harsh fills' if a.harsh else ''}")
        print(f"{'month':<4}{'net':>9}{'n':>5}{'win%':>6}{'worst':>8}{'dd':>8}"
              f"{'run':>4}{'tune':>9}{'n':>4}{'unseen':>9}{'n':>4}")
        for r in rows:
            x, tu, un = r["all"], r["tune"], r["unseen"]
            print(f"{MONTH_NAMES[r['m']]:<4}{x['net']:>9,.2f}{x['trades']:>5}"
                  f"{x['win_rate']:>6.1f}{x['worst']:>8,.2f}{x['max_dd']:>8,.2f}"
                  f"{x['loss_run']:>4}{tu['net']:>9,.2f}{tu['trades']:>4}"
                  f"{un['net']:>9,.2f}{un['trades']:>4}")
        tot = stats(allt, 1000.0)
        print(f"     continuous: net {tot['net']:+,.2f}  end {tot['end']:,.2f}"
              f"  trades {tot['trades']}  win {tot['win_rate']}%"
              f"  worst {tot['worst']:,.2f}  dd {tot['max_dd']:,.2f}"
              f"  run {tot['loss_run']}")
        holds = [x["hold_min"] for x in allt]
        if holds:
            print(f"     hold minutes: total {sum(holds):,.0f}"
                  f"  mean {sum(holds) / len(holds):.1f}")
        report[tag] = {"months": rows, "total": tot}
    (OUT / "sim5_results.json").write_text(json.dumps(report, indent=1))
    print("\nwrote sandbox/sim5_results.json")


if __name__ == "__main__":
    main()
