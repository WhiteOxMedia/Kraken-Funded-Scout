"""diag_exits2.py — Anthony's exit rules, same 3,406 entries (Dec 11).

A. current get-out (recorded).
B. $30 fixed dollar stop, no take, hold to the stop or the recorded trend break.
C. B + add at +0.5%, twice, stop moves up to lock the added money.
D. C + 5% trailing stop from the high.
E. C with a $10 stop.
F. wick scalp.

SAME ENTRIES, SAME COSTS for every rule; path from ohlcv_cache.db.
LIMIT, said plainly: the cache holds 1-HOUR bars. A 1-minute thrust and a
10-minute stop (rule F) cannot be measured from it. F is reported NOT
MEASURABLE, and an hour-bar proxy is shown separately and labelled.
"""
import json
import sqlite3
from datetime import datetime
from statistics import mean, median

import contest_account as ca

BARS = 4
START = 1000.0
COST_FRAC = 0.0008          # fallback cost when cost_rt is missing


def _ts(s):
    try:
        return datetime.fromisoformat(str(s)).timestamp()
    except Exception:
        return None


def load_closes():
    rows, seen = [], set()
    for line in open("contest_trades.jsonl", encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if str(r.get("pair") or "").upper().startswith("FAKE"):
            continue
        key = (r.get("pair"), r.get("sold_at"), r.get("entry"), r.get("exit"),
               r.get("size"))
        if key in seen:
            continue
        seen.add(key)
        e, x, size, net = (r.get("entry"), r.get("exit"), r.get("size"),
                           r.get("pnl_net"))
        if None in (e, x, size, net) or float(e) <= 0 or float(size) <= 0:
            continue
        t1 = _ts(r.get("sold_at"))
        held = float(r.get("held_min") or 0.0)
        rows.append({"pair": r["pair"], "entry": float(e), "exit": float(x),
                     "size": float(size), "net": float(net),
                     "cost": float(r.get("cost_rt") or 0.0),
                     "held": held, "t0": (t1 - held * 60.0) if t1 else None,
                     "t1": t1, "peak": r.get("peak_net_usd")})
    return rows


con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
con.row_factory = sqlite3.Row
closes = load_closes()
cache = {}


def path(pair, t0):
    k = (pair, int(t0))
    if k not in cache:
        cache[k] = con.execute(
            "select ts, open, high, low, close from ohlcv where pair=? and ts>=? "
            "order by ts limit ?", (pair, int(t0 * 1000), BARS)).fetchall()
    return cache[k]


def evaluate(name, fn):
    nets, held, wins = [], [], 0
    for c in closes:
        if not c["t0"]:
            continue
        bars = path(c["pair"], c["t0"])
        if not bars:
            continue
        out = fn(c, bars)
        if out is None:
            continue
        net, hours = out
        nets.append(net)
        held.append(hours * 60.0)
        wins += 1 if net > 0 else 0
    n = len(nets)
    if not n:
        return {"rule": name, "n": 0}
    raw = list(nets)
    nets.sort()
    top5 = sum(nets[-5:])
    total = sum(nets)
    return {"rule": name, "n": n, "win": round(100 * wins / n, 1),
            "mean": round(total / n, 2), "median": round(median(nets), 2),
            "total": round(total, 2), "worst": round(nets[0], 2),
            "top5": [round(x, 2) for x in nets[-5:]],
            "top5_share": round(100 * top5 / total, 1) if total else 0.0,
            "worst_pct_start": round(100 * nets[0] / START, 1),
            "held": round(mean(held), 1)}


def fee(c):
    return c["cost"] if c["cost"] else c["entry"] * c["size"] * COST_FRAC


def leg(c, px, size):
    return (px / c["entry"] - 1.0) * size


# ── A. recorded get-out ────────────────────────────────────────────────────
def rule_a(c, bars):
    return c["net"], max(c["held"], 1) / 60.0


# ── money stops ────────────────────────────────────────────────────────────
def stop_rule(stop_usd, trend_break=True):
    def _r(c, bars):
        size = c["size"]
        cost = fee(c)
        stop_px = c["entry"] - (stop_usd + cost) / size
        for i, b in enumerate(bars, 1):
            if b["low"] <= stop_px:
                return -stop_usd, i
            if trend_break and i == len(bars):
                return leg(c, b["close"], size) - cost, i
        return leg(c, bars[-1]["close"], size) - cost, len(bars)
    return _r


def adds_rule(stop_usd, trail_pct=None, max_adds=2):
    """Add at +0.5%, twice. The stop moves up to the add price."""
    def _r(c, bars):
        size0 = c["size"]
        cost = fee(c)
        units = size0
        adds = 0
        stop_px = c["entry"] - (stop_usd + cost) / size0
        peak = c["entry"]
        for i, b in enumerate(bars, 1):
            peak = max(peak, b["high"])
            # add on the way up, at the first touch of each +0.5% step
            while adds < max_adds and b["high"] >= c["entry"] * (1 + 0.005 * (adds + 1)):
                adds += 1
                units += size0
                stop_px = max(stop_px, c["entry"] * (1 + 0.005 * adds))
            if trail_pct is not None:
                stop_px = max(stop_px, peak * (1 - trail_pct / 100.0))
            if b["low"] <= stop_px:
                loss = leg(c, stop_px, units) - cost * (1 + adds)
                return loss, i
        return leg(c, bars[-1]["close"], units) - cost * (1 + adds), len(bars)
    return _r


# ── F proxy (hour bars, labelled) ──────────────────────────────────────────
def rule_f_proxy(c, bars):
    """Thrust in the entry hour, buy the pullback to the bar's midpoint, exit
    at the top of that bar's wick or at +$1 net, stop $10, time stop 10 min
    (1 bar). This is a PROXY on 1-hour bars, not the 1-minute rule."""
    size = c["size"]
    cost = fee(c)
    b = bars[0]
    rng = max(b["high"] - b["low"], 1e-12)
    thrust = (b["high"] - b["open"]) / b["open"] >= 0.005
    if not thrust:
        return None
    buy = b["low"] + rng * 0.5
    if buy >= b["high"]:
        return None
    stop = buy - (10.0 + cost) / size
    target_net = buy + (1.0 + cost) / size * 1.0
    if b["low"] <= stop and b["high"] >= target_net:
        return -10.0, 1.0          # both touched: the stop is the safe read
    if b["low"] <= stop:
        return -10.0, 1.0
    take = min(target_net, b["high"])
    return leg({"entry": buy, "size": size}, take, size) - cost, 1.0


rules = [
    ("A current get-out", rule_a),
    ("B $30 stop", stop_rule(30.0)),
    ("C $30 stop + adds", adds_rule(30.0)),
    ("D C + 5% trail", adds_rule(30.0, trail_pct=5.0)),
    ("E $10 stop + adds", adds_rule(10.0)),
    ("F wick scalp (proxy)", rule_f_proxy),
]
out = []
for name, fn in rules:
    r = evaluate(name, fn)
    out.append(r)
    if not r.get("n"):
        print(f"{name:<22} NOT MEASURABLE")
        continue
    print(f"{r['rule']:<22} n={r['n']:<5} win={r['win']:>5}% mean=${r['mean']:>7.2f} "
          f"med=${r['median']:>6.2f} total=${r['total']:>9.2f} worst=${r['worst']:>8.2f} "
          f"({r['worst_pct_start']}% of start) top5={r['top5_share']}% held={r['held']}m")
json.dump(out, open("exit_study2.json", "w"), indent=1)

# ── who made the money ─────────────────────────────────────────────────────
print("\nBIG WINNERS — what they looked like at entry (hour bar)")


def shape(c, bars):
    b = bars[0]
    rng = max(b["high"] - b["low"], 1e-12)
    up = (b["high"] - b["open"]) / b["open"]
    if up >= 0.005 and c["entry"] <= b["low"] + rng * 0.5:
        return "thrust then pullback (wick start)"
    if up >= 0.005 and b["close"] >= b["high"] - rng * 0.1:
        return "breakout"
    if up < 0.005:
        return "slow drift"
    return "thrust, no pullback"


import collections
shape_count = collections.Counter()
rows_b = [c for c in closes if c["t0"] and path(c["pair"], c["t0"])]
by_net = sorted(rows_b, key=lambda c: c["net"])
top20 = by_net[-20:]
print("top 20 closes overall:")
for c in top20:
    s = shape(c, path(c["pair"], c["t0"]))
    shape_count[s] += 1
    print(f"  {c['pair']:<12} net ${c['net']:>8.2f} held {int(c['held'])}m  {s}")

# top 5 by the 3% stop's money == the biggest moves the stop would have caught
print("\ntop 5 of the $30 stop's money:")
stop5 = sorted([c for c in rows_b], key=lambda c: c["net"])[-5:]
for c in stop5:
    print(f"  {c['pair']:<12} net ${c['net']:>8.2f}  {shape(c, path(c['pair'], c['t0']))}")

print("\nshape of the top 20:", dict(shape_count))
json.dump({"top20": [{"pair": c["pair"], "net": c["net"],
                      "shape": shape(c, path(c["pair"], c["t0"]))} for c in top20],
           "shapes": dict(shape_count)},
          open("winner_shapes.json", "w"), indent=1)
