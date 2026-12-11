"""diag_exits.py — same entries, different exit rules (Dec 11).

Every rule sees the SAME entry: same pair, same entry price, same size, same
round-trip cost. Only the exit differs. Paths come from ohlcv_cache.db.

LIMIT, said plainly: the cache holds 1-HOUR bars only. A 15- or 30-minute stop
cannot be measured from it. Those two rules are reported as NOT MEASURABLE.
A 60-minute time stop is the first bar close.
"""
import json
import sqlite3
from datetime import datetime
from statistics import mean, median

import contest_account as ca

BARS = 4          # horizon: 4 hours of 1h bars
TRAIL = 0.01      # trailing stop 1% under the running high


def _ts(s):
    try:
        return datetime.fromisoformat(str(s)).timestamp()
    except Exception:
        return None


def load_closes():
    rows = []
    seen = set()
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
        e, x, size = r.get("entry"), r.get("exit"), r.get("size")
        net = r.get("pnl_net")
        if None in (e, x, size, net) or float(e) <= 0 or float(size) <= 0:
            continue
        t1 = _ts(r.get("sold_at"))
        held = float(r.get("held_min") or 0.0)
        t0 = (t1 - held * 60.0) if t1 else None
        rows.append({"pair": r["pair"], "entry": float(e), "exit": float(x),
                     "size": float(size), "net": float(net),
                     "gross": float(r.get("pnl_gross") or 0.0),
                     "cost": float(r.get("cost_rt") or 0.0),
                     "goal_pct": r.get("goal_pct"),
                     "t0": t0, "t1": t1, "held": held,
                     "peak": r.get("peak_net_usd")})
    return rows


con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
con.row_factory = sqlite3.Row
_lo, _hi, _n = con.execute("select min(ts), max(ts), count(*) from ohlcv").fetchone()
print(f"cache: {_n} bars {datetime.fromtimestamp(_lo/1000)} .. "
      f"{datetime.fromtimestamp(_hi/1000)}")
closes = load_closes()
print(f"closes: {len(closes)}  with entry time: "
      f"{sum(1 for c in closes if c['t0'])}")

cache = {}


def path(pair, t0):
    """Up to BARS 1h bars from the entry bar."""
    k = (pair, t0)
    if k in cache:
        return cache[k]
    bars = con.execute(
        "select ts, open, high, low, close from ohlcv where pair=? and ts>=? "
        "order by ts limit ?", (pair, int(t0 * 1000), BARS)).fetchall()
    cache[k] = bars
    return bars


def run_rule(name, pick):
    """pick(ctx) -> (exit_price, why, bars_used) or None to skip."""
    nets, held, wins, skipped = [], [], 0, 0
    for c in closes:
        if not c["t0"]:
            skipped += 1
            continue
        bars = path(c["pair"], c["t0"])
        if not bars:
            skipped += 1
            continue
        cost = c["cost"]                      # recorded round-trip cost
        out = pick(c, bars, cost)
        if out is None:
            skipped += 1
            continue
        px, used = out
        net = (px / c["entry"] - 1.0) * c["size"] - cost
        nets.append(net)
        held.append(used * 60.0)
        wins += 1 if net > 0 else 0
    n = len(nets)
    if not n:
        return {"rule": name, "n": 0, "skipped": skipped}
    raw = list(nets)
    nets.sort()
    k = max(1, int(n * 0.01))
    trimmed = nets[k:n - k] or nets
    sd = (sum((x - mean(raw)) ** 2 for x in raw) / max(1, n - 1)) ** 0.5
    top5 = sum(sorted(raw)[-5:])
    return {"rule": name, "n": n, "skipped": skipped,
            "win": round(100.0 * wins / n, 1),
            "mean": round(mean(raw), 4),
            "total": round(sum(raw), 2),
            "median": round(median(nets), 4),
            "worst": round(nets[0], 2),
            "trimmed": round(mean(trimmed), 4),
            "t": round(mean(raw) / (sd / n ** 0.5), 2) if sd else 0.0,
            "top5_share": round(100.0 * top5 / sum(raw), 1) if sum(raw) else 0.0,
            "held_min": round(mean(held), 1)}


def take(pct):
    def _p(c, bars, cost):
        target = c["entry"] * (1.0 + pct / 100.0)
        for i, b in enumerate(bars, 1):
            if b["high"] >= target:
                return target, i
        return bars[-1]["close"], len(bars)
    return _p


def take_usd(usd):
    def _p(c, bars, cost):
        target = c["entry"] * (1.0 + (usd + cost) / c["size"])
        for i, b in enumerate(bars, 1):
            if b["high"] >= target:
                return target, i
        return bars[-1]["close"], len(bars)
    return _p


def trail(c, bars, cost):
    peak = c["entry"]
    for i, b in enumerate(bars, 1):
        peak = max(peak, b["high"])
        if b["close"] <= peak * (1.0 - TRAIL):
            return b["close"], i
    return bars[-1]["close"], len(bars)


def hard_stop(c, bars, cost):
    stop = c["entry"] * 0.97
    for i, b in enumerate(bars, 1):
        if b["low"] <= stop:
            return stop, i
    return bars[-1]["close"], len(bars)


def time_stop(mins):
    def _p(c, bars, cost):
        for i, b in enumerate(bars, 1):
            if i * 60 >= mins:
                return b["close"], i
        return bars[-1]["close"], len(bars)
    return _p


def current(c, bars, cost):
    """The recorded get-out: hold to the real close."""
    return (c["exit"], round((c["t1"] - c["t0"]) / 60.0 / 60.0) or 1)


rules = [
    ("current get-out (recorded)", current),
    ("take +$1.00 net", take_usd(1.00)),
    ("take +0.5%", take(0.5)),
    ("take +1%", take(1.0)),
    ("trailing 1% under peak", trail),
    ("hard stop 3%", hard_stop),
    ("time stop 60m", time_stop(60)),
]
out = [run_rule(n, f) for n, f in rules]
for r in out:
    if r["n"]:
        print(f"{r['rule']:<28} n={r['n']:<5} win={r['win']:>5}% "
              f"mean=${r['mean']:>8.4f} total=${r['total']:>10.2f} "
              f"med=${r['median']:>7.3f} worst=${r['worst']:>8.2f} "
              f"trim=${r['trimmed']:>7.3f} t={r['t']:>5} "
              f"top5={r['top5_share']}% held={r['held_min']}m")
    else:
        print(f"{r['rule']:<28} NOT MEASURABLE (no cached path) skip={r['skipped']}")
print("time stop 15m / 30m          NOT MEASURABLE: cache holds 1h bars only")

out.append({"rule": "time stop 15m", "n": 0, "note": "1h cache"})
out.append({"rule": "time stop 30m", "n": 0, "note": "1h cache"})
json.dump(out, open("exit_study.json", "w"), indent=1)
print("wrote exit_study.json")

# ── hour 15, out of sample ──────────────────────────────────────────
seq = sorted([c for c in closes], key=lambda c: c["t1"] or 0)
half = len(seq) // 2
fit, test = seq[:half], seq[half:]


def hour_stats(rows, hour=15):
    pick = [c for c in rows
            if c["t1"] and datetime.fromtimestamp(c["t1"]).hour == hour]
    if not pick:
        return {"n": 0}
    nets = [c["net"] for c in pick]
    sd = (sum((x - mean(nets)) ** 2 for x in nets) / max(1, len(nets) - 1)) ** 0.5
    t = mean(nets) / (sd / len(nets) ** 0.5) if sd else 0.0
    return {"n": len(pick), "win": round(100 * sum(1 for x in nets if x > 0) / len(nets), 1),
            "mean": round(mean(nets), 4), "total": round(sum(nets), 2),
            "median": round(median(nets), 3), "t": round(t, 2)}


h_fit, h_test = hour_stats(fit), hour_stats(test)
all_h = hour_stats(seq)
print(f"\nHOUR 15 — all: {all_h}")
print(f"HOUR 15 — fit half (first {half}): {h_fit}")
print(f"HOUR 15 — TEST half (last {len(test)}): {h_test}")
print(f"halves: {seq[0]['t1']} .. {seq[half-1]['t1']} | "
      f"{seq[half]['t1']} .. {seq[-1]['t1']}")
json.dump({"all": all_h, "fit": h_fit, "test": h_test,
           "split_ts": seq[half]["t1"]}, open("hour15_oos.json", "w"), indent=1)
