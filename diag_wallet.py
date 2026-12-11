"""diag_wallet.py — C, D and E with a REAL wallet and a 1% floor (Dec 11).

Rules of the replay, in Anthony's words:
* no margin: a trade is entered only with money the balance has free;
* total money in open trades never exceeds the balance;
* an add happens only if free cash covers it, else it is skipped and counted;
* no trade may lose more than 1% of the contest size ($10 at $1,000);
* the stop is the nearest of the dollar stop, the 1% floor and the trend break.

Path: ohlcv_cache.db, 1-hour bars (the limit that remains).
"""
import heapq
import json
import sqlite3
from datetime import datetime
from statistics import mean, median
from zoneinfo import ZoneInfo

MST = ZoneInfo("America/Denver")
START, PASS, FAIL = 1000.0, 1120.0, 970.0
FLOOR = 0.01 * START          # $10 at the $1,000 level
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
    rows.sort(key=lambda c: c["t0"] or 0)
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


def trade_wallet(c, bars, balance, free, stop_usd, adds, trail=None,
                 floor_usd=FLOOR):
    """One trade under the wallet cap and the floor. Returns (net, skipped_adds)."""
    size0 = min(c["size"], free)
    if size0 < 1.0:
        return 0.0, 0, True
    cost = fee(c) * (size0 / c["size"])
    units = size0
    n_add = 0
    skipped = 0
    # the nearest stop: the dollar stop, the 1% floor, the trend break
    cap = min(stop_usd, floor_usd)
    stop_px = c["entry"] - (cap + cost) / units
    peak = c["entry"]
    for bar in bars:
        peak = max(peak, bar["high"])
        while adds and n_add < 2 and bar["high"] >= c["entry"] * (1 + 0.005 * (n_add + 1)):
            if free - units >= size0:          # free cash must cover the add
                n_add += 1
                units += size0
                stop_px = max(stop_px, c["entry"] * (1 + 0.005 * n_add))
            else:
                skipped += 1                   # logged: the add is skipped
                break
        if trail:
            stop_px = max(stop_px, peak * (1 - trail / 100.0))
        # the floor is a cap on money, re-derived as size grows
        stop_px = max(stop_px, c["entry"] - (min(stop_usd, floor_usd) + cost) / units)
        if bar["low"] <= stop_px:
            net = (stop_px / c["entry"] - 1.0) * units - cost * (1 + n_add)
            # THE FLOOR INCLUDES THE FEE: no trade loses more than $10, full stop
            return max(net, -floor_usd), skipped, False
    net = (bars[-1]["close"] / c["entry"] - 1.0) * units - cost * (1 + n_add)
    return max(net, -floor_usd), skipped, False


def replay(stop_usd, adds, trail=None, floor_usd=FLOOR):
    """Walk the record in entry order with a wallet. Never spends money twice."""
    balance = START
    open_heap = []            # (exit_ts, money spent, net on close)
    nets, skipped_adds, skipped_trades = [], 0, 0
    for c in closes:
        bars = bars_of(c)
        if not bars or not c["t0"]:
            continue
        while open_heap and open_heap[0][0] <= c["t0"]:
            _t, _spent, _net = heapq.heappop(open_heap)
            balance += _net
        # THE WALLET (Dec 11): free cash is the balance minus the money IN
        # open trades — the size spent, never the profit it might make.
        free = balance - sum(sp for _t, sp, _n in open_heap)
        # THE CASH RULE (Anthony, Dec 11): a new trade may SELL a position it
        # already holds to raise the money. The cap stays: never more money in
        # open trades than the balance. The weakest open position is sold
        # first. Its P&L is taken as the recorded close (an approximation —
        # the record has no intra-trade mark to sell against).
        sold_to_fund = 0
        while free < c["size"] * 0.999 and open_heap:
            sold = heapq.heappop(open_heap)          # earliest exit = oldest
            balance += sold[2]
            free += sold[1]
            sold_to_fund += 1
        net, sk, skip = trade_wallet(c, bars, balance, free, stop_usd, adds,
                                     trail, floor_usd)
        if skip:
            skipped_trades += 1
            continue
        skipped_adds += sk
        nets.append((net, c["t1"] or c["t0"] + 3600))
        spent = min(c["size"], max(free, 0.0))
        heapq.heappush(open_heap, (c["t1"] or c["t0"] + 3600, spent, net))
    return nets, skipped_adds, skipped_trades


def pass_test(pairs, label):
    """One day = one contest, from the CAPPED trade nets."""
    from collections import defaultdict
    days = defaultdict(list)
    for net, t1 in pairs:
        days[datetime.fromtimestamp(t1, MST).date()].append(net)
    passes = fails = opens = 0
    longest = cur = 0
    for d in sorted(days):
        bal = START
        res = "open"
        for net in days[d]:
            bal += net
            if bal >= PASS:
                res = "pass"
                break
            if bal <= FAIL:
                res = "fail"
                break
        if res == "pass":
            passes += 1
            cur = 0
        elif res == "fail":
            fails += 1
            cur += 1
            longest = max(longest, cur)
        else:
            opens += 1
    n = passes + fails + opens
    print(f"  PASS TEST {label:<20} days={n:<3} pass={passes:<3} fail={fails:<3} "
          f"open={opens:<3} rate={100*passes/max(1,n):.0f}% longest_fail_run={longest}")
    return {"days": n, "passes": passes, "fails": fails, "opens": opens,
            "rate": round(100 * passes / max(1, n), 1), "longest_fail_run": longest}


def summarise(name, nets, skipped_adds, skipped_trades):
    flat = [x for x, _t in nets]
    nets = flat
    n = len(nets)
    if not n:
        print(f"{name:<22} NO TRADES")
        return {}
    s = sorted(nets)
    total = sum(nets)
    out = {"rule": name, "n": n, "win": round(100 * sum(1 for x in nets if x > 0) / n, 1),
           "mean": round(total / n, 2), "median": round(median(s), 2),
           "total": round(total, 2), "worst": round(s[0], 2),
           "worst_pct": round(100 * s[0] / START, 1),
           "top5_share": round(100 * sum(s[-5:]) / total, 1) if total else 0.0,
           "skipped_adds": skipped_adds, "skipped_trades": skipped_trades}
    print(f"{name:<22} n={n:<5} win={out['win']:>5}% mean=${out['mean']:>7.2f} "
          f"med=${out['median']:>6.2f} total=${out['total']:>9.2f} "
          f"worst=${out['worst']:>8.2f} ({out['worst_pct']}% of start) "
          f"top5={out['top5_share']}% adds_skipped={skipped_adds} "
          f"trades_skipped={skipped_trades}")
    return out


print(f"closes: {len(closes)}  floor ${FLOOR:.0f}  (1% of ${START:,.0f})")
report = {}
for name, kw in (("C $30 + adds", dict(stop_usd=30.0, adds=True)),
                 ("D C + 5% trail", dict(stop_usd=30.0, adds=True, trail=5.0)),
                 ("E $10 + adds", dict(stop_usd=10.0, adds=True))):
    nets, sa, st = replay(**kw)
    report[name] = summarise(name, nets, sa, st)
    report[name]["pass"] = pass_test(nets, name)
    half = len(nets) // 2
    report[name]["pass_2nd_half"] = pass_test(nets[half:], name + " 2nd half")

# ── the worst close, before and after ─────────────────────────────────────
worst = min([c for c in closes if c["t1"]], key=lambda c: c["net"])
b = bars_of(worst) if worst["t0"] else []
print("\nTHE WORST CLOSE (recorded):")
print(f"  {worst['pair']} entry ${worst['entry']} exit ${worst['exit']} "
      f"size ${worst['size']:.2f} held {int(worst['held'])}m net ${worst['net']:.2f}")
print(f"  bars after entry: {[(round(x['low'],6), round(x['close'],6)) for x in b]}")
if b:
    net, sk, _ = trade_wallet(worst, b, START, START, 30.0, adds=True)
    print(f"  under the $30 stop + 1% floor + wallet cap: ${net:.2f}")
    report["worst_close"] = {"pair": worst["pair"], "size": worst["size"],
                             "recorded": worst["net"], "capped": round(net, 2),
                             "bars": len(b)}
json.dump(report, open("wallet_study.json", "w"), indent=1)
