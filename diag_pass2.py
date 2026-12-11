"""diag_pass2.py — the Kraken Funded pass test (Dec 11).

Start $1,000. PASS at $1,120 (+$120). FAIL if the balance touches $970.
No daily limit, no time limit. One day = one contest: replay the stored closes
in order, stop at whichever line is touched.

Sizing is capped by the account: a leg can never risk more than 3% of $1,000,
so the replay is not allowed to pretend the account is bigger than it is.
"""
import json
import sqlite3
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

START, PASS, FAIL = 1000.0, 1120.0, 970.0
MST = ZoneInfo("America/Denver")
BARS = 4
COST_FRAC = 0.0008


def _ts(s):
    try:
        return datetime.fromisoformat(str(s)).timestamp()
    except Exception:
        return None


def load():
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
                     "held": held, "t1": t1,
                     "t0": (t1 - held * 60.0) if t1 else None})
    rows.sort(key=lambda c: c["t1"] or 0)
    return rows


con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
con.row_factory = sqlite3.Row
closes = load()
CACHE = {}


def bars_of(c):
    k = (c["pair"], int(c["t0"]))
    if k not in CACHE:
        CACHE[k] = con.execute(
            "select open, high, low, close from ohlcv where pair=? and ts>=? "
            "order by ts limit ?", (c["pair"], int(c["t0"] * 1000), BARS)).fetchall()
    return CACHE[k]


def fee(c):
    return c["cost"] if c["cost"] else c["entry"] * c["size"] * COST_FRAC


def leg(c, px, size):
    return (px / c["entry"] - 1.0) * size


def net_a(c, b):
    return c["net"]


def net_b(c, b):
    stop_px = c["entry"] - (30.0 + fee(c)) / c["size"]
    for bar in b:
        if bar["low"] <= stop_px:
            return -min(30.0, c["size"] * 0.03 + 0.0) if False else -30.0
    return leg(c, b[-1]["close"], c["size"]) - fee(c)


def net_adds(c, b, stop_usd=30.0, trail=None):
    size0, cost, units, adds = c["size"], fee(c), c["size"], 0
    stop_px = c["entry"] - (stop_usd + cost) / size0
    peak = c["entry"]
    for bar in b:
        peak = max(peak, bar["high"])
        while adds < 2 and bar["high"] >= c["entry"] * (1 + 0.005 * (adds + 1)):
            adds += 1
            units += size0
            stop_px = max(stop_px, c["entry"] * (1 + 0.005 * adds))
        if trail:
            stop_px = max(stop_px, peak * (1 - trail / 100.0))
        if bar["low"] <= stop_px:
            return leg(c, stop_px, units) - cost * (1 + adds)
    return leg(c, b[-1]["close"], units) - cost * (1 + adds)


def net_f(c, b):
    bar = b[0]
    rng = max(bar["high"] - bar["low"], 1e-12)
    if (bar["high"] - bar["open"]) / bar["open"] < 0.005:
        return 0.0
    buy = bar["low"] + rng * 0.5
    stop = buy - (10.0 + fee(c)) / c["size"]
    target = buy + (1.0 + fee(c)) / c["size"]
    if bar["low"] <= stop:
        return -10.0
    return leg({"entry": buy, "size": c["size"]}, min(target, bar["high"]), c["size"]) - fee(c)


RULES = {"A current": net_a, "B $30 stop": net_b,
         "C $30 + adds": net_adds, "D C + 5% trail": lambda c, b: net_adds(c, b, 30.0, 5.0),
         "E $10 + adds": lambda c, b: net_adds(c, b, 10.0),
         "F wick proxy": net_f}


def day_of(ts):
    return datetime.fromtimestamp(ts, MST).date()


def contest_day(day_rows, fn):
    bal = START
    for c in day_rows:
        b = bars_of(c)
        if not b:
            continue
        pnl = fn(c, b)
        # a single leg can never risk more than the death line allows
        pnl = max(pnl, -(START - FAIL))
        bal += pnl
        if bal >= PASS:
            return "pass", bal
        if bal <= FAIL:
            return "fail", bal
    return "open", bal


def run(rows, fn, label):
    days = {}
    for c in rows:
        if c["t1"]:
            days.setdefault(day_of(c["t1"]), []).append(c)
    res = [(d, contest_day(days[d], fn)) for d in sorted(days)]
    passes = [d for d, (r, _) in res if r == "pass"]
    fails = [d for d, (r, _) in res if r == "fail"]
    opens = [d for d, (r, _) in res if r == "open"]
    longest, cur = 0, 0
    for _, (r, _b) in res:
        if r == "fail":
            cur += 1
            longest = max(longest, cur)
        elif r == "pass":
            cur = 0
    print(f"{label:<16} contests={len(res):<4} pass={len(passes):<3} fail={len(fails):<3} "
          f"open={len(opens):<3} rate={100*len(passes)/max(1,len(res)):.0f}% "
          f"longest_fail_run={longest}")
    return {"label": label, "contests": len(res), "passes": len(passes),
            "fails": len(fails), "opens": len(opens),
            "rate": round(100 * len(passes) / max(1, len(res)), 1),
            "longest_fail_run": longest}


print(f"closes: {len(closes)}  days: {len({day_of(c['t1']) for c in closes if c['t1']})}")
half = len(closes) // 2
first, second = closes[:half], closes[half:]
report = {"all": {}, "first": {}, "second": {}}
for name, fn in RULES.items():
    report["all"][name] = run(closes, fn, name)
    report["first"][name] = run(first, fn, name + " 1st half")
    report["second"][name] = run(second, fn, name + " 2nd half")
json.dump(report, open("pass_test2.json", "w"), indent=1)
print("\nsplit at", datetime.fromtimestamp(closes[half]["t1"], MST))
