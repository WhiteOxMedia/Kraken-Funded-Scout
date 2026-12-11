"""diag_live_stops.py — why did three live paper entries stop out? (Dec 11)

Three questions, three numbers:
  1. LATE ENTRY: how far below the thrust bar's close is the midpoint entry?
  2. SPREAD: what is the live bid-ask on these coins, against 0.08% round trip?
  3. CHOP: is the live 1-minute range wider than September's, on the same coins?

Reads only. Sends nothing. No order, no money.
"""
import json
import sqlite3
import urllib.request

PAIRS = ["PUMPUSD", "GRASSUSD"]
THRUST, TARGET, STOP_PCT, CLOCK = 0.005, 0.015, 0.003, 120

con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)


def setups(rows):
    out = []
    i = 0
    while i < len(rows) - 2:
        ts, op, hi, lo, cl = rows[i]
        if op > 0 and (cl - op) / op >= THRUST:
            mid = (hi + lo) / 2
            for j in (i + 1, i + 2):
                if j < len(rows) and rows[j][3] <= mid:
                    out.append((rows[j][0], op, hi, lo, cl, mid))
                    i = j
                    break
        i += 1
    return out


def run(rows, label):
    st = setups(rows)
    stops = wins = 0
    late = []
    for ets, op, hi, lo, cl, mid in st:
        late.append((cl - mid) / cl * 100)
        stop, target = mid * (1 - STOP_PCT), mid * (1 + TARGET)
        for k in range(len(rows)):
            if rows[k][0] <= ets:
                continue
            t2, o2, h2, l2, c2 = rows[k]
            if l2 <= stop:
                stops += 1
                break
            if h2 >= target:
                wins += 1
                break
            if t2 - ets >= CLOCK * 60:
                break
    n = len(st)
    if not n:
        print(f"{label}: no setups")
        return
    late.sort()
    print(f"{label}: setups {n}  stops {stops} ({stops/n*100:.0f}%)  "
          f"targets {wins} ({wins/n*100:.0f}%)  "
          f"entry below close: median {late[n//2]:.2f}%  worst {late[-1]:.2f}%")


print("=== 1. LATE ENTRY: the midpoint sits below the thrust close ===")
live = {}
for p in PAIRS:
    rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                       "and ts>=1797002400 order by ts", (p,)).fetchall()
    live[p] = rows
    run(rows, f"LIVE  {p} (today from 08:00)")
for p in PAIRS:
    rows = con.execute("select ts,open,high,low,close from ohlcv1m where pair=? "
                       "and ts between 1789000000 and 1791000000 order by ts",
                       (p,)).fetchall()
    run(rows, f"TAPE  {p} (September)")

print()
print("=== 2. SPREAD NOW, against 0.08% round trip ===")
for p in PAIRS:
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(
            f"https://api.kraken.com/0/public/Ticker?pair={p}",
            headers={"User-Agent": "scout"}), timeout=15))
        r = list(d["result"].values())[0]
        bid, ask = float(r["b"][0]), float(r["a"][0])
        sp = (ask - bid) / ((ask + bid) / 2) * 100
        print(f"{p}: bid {bid} ask {ask} spread {sp:.3f}% one side "
              f"({sp*2:.3f}% round trip)")
    except Exception as exc:
        print(f"{p}: ticker failed: {exc}")

print()
print("=== 3. CHOP: the 1-minute range, live against September ===")
for p in PAIRS:
    for label, rows in (("LIVE", live[p]),
                        ("TAPE", con.execute(
                            "select ts,open,high,low,close from ohlcv1m where pair=? "
                            "and ts between 1789000000 and 1791000000 order by ts",
                            (p,)).fetchall())):
        rng = [(hi - lo) / op * 100 for ts, op, hi, lo, cl in rows if op > 0]
        if not rng:
            continue
        rng.sort()
        n = len(rng)
        print(f"{p} {label}: bars {n}  median range {rng[n//2]:.3f}%  "
              f"p90 {rng[int(n*0.9)]:.3f}%  max {rng[-1]:.3f}%")
