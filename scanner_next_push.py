"""scanner_next_push.py — the exact text the scanner WOULD push next (Dec 11).

Finds the newest wick setup on the live feed, then runs the scanner's own
instruction builder on it. Sends NOTHING. No order, no money.
"""
import logging
import time

src = open("background_scanner.py", encoding="utf-8").read()
start = src.index("TRADE_OPEN_FILE = os.path.join(")
end = src.index("def _record_push_result(")
ns = {"os": __import__("os"), "json": __import__("json"), "time": time,
      "re": __import__("re"),
      "logger": logging.getLogger("scout"), "__file__": "background_scanner.py"}
exec(src[start:end], ns)

# the pair-key regex and the instruction builder, without booting the scanner
a = src.index("_PUSH_SYM_RE = re.compile(")
b = src.index("def _push_arm_pair(")
exec(src[a:b], ns)
c = src.index("def _scout_instruction(")
d = src.index("def _push_to_phone(")
exec(src[c:d], ns)

import sqlite3

import scout_push as sp

PAIRS = ["FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD", "SOLUSD",
         "XPLUSD", "GRASSUSD", "NEARUSD"]
con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
best = None
for p in PAIRS:
    rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                       "where pair=? order by ts desc limit 200", (p,)).fetchall()[::-1]
    for i in range(len(rows) - 2):
        ts, op, hi, lo, cl = rows[i]
        if op <= 0 or (cl - op) / op < 0.005:
            continue
        mid = (hi + lo) / 2
        for j in (i + 1, i + 2):
            if j < len(rows) and rows[j][3] <= mid:
                if not best or rows[j][0] > best[0]:
                    best = (rows[j][0], p, mid)
                break
if not best:
    print("no setup in the last 200 minutes")
    raise SystemExit(0)
ts, pair, mid = best
coin = pair.replace("USD", "")
old = f"BUY NOW — {coin}/USD"
new = ns["_scout_instruction"](old, False, "entry")
print(f"setup: {pair} at {time.strftime('%Y-%m-%d %H:%M', time.localtime(ts))}")
print("OLD text :", old)
print("NEW text :")
print(new)
