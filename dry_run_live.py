"""dry_run_live.py — every step a live challenge would take, printed (Dec 11).

DRY RUN. It sends no order, touches no money and does not set wick_rule.on.
The contest is started on a TEMP state file, so the live contest is untouched.
Pushes go to a TEST topic (the real topic plus "-test"), never to the phone.
"""
import json
import sqlite3
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp
from zoneinfo import ZoneInfo

import contest_account as ca

MST = ZoneInfo("America/Denver")
TIER = 1000
SIZE_TIER = 1000.0
TARGET, STOP_PCT, CLOCK = 0.015, 0.003, 120
PAIR = "PUMPUSD"
tmp = Path(mkdtemp())


def say(step: str, text: str) -> None:
    print(f"[{step}] {text}")


def push_test(text: str, title: str) -> int | str:
    try:
        topic = open("push_topic.txt", encoding="utf-8").read().strip() + "-test"
    except Exception:
        return "no topic"
    req = urllib.request.Request(f"https://ntfy.sh/{topic}",
                                 data=text.encode(),
                                 headers={"Title": title, "Priority": "high"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status
    except Exception as exc:
        return f"error: {exc}"


# 1. start a contest through the real function, on a temp state file
live_state, live_lock = ca.STATE_FILE, ca.STATE_LOCK_FILE
ca.STATE_FILE, ca.STATE_LOCK_FILE = tmp / "contest_account.json", tmp / "contest_account.json.lock"
try:
    st = ca.new_contest(TIER, reason="won")
    say("1 contest", f"new_contest(1000, reason='won') -> id {st['contest_id']}, "
                     f"size ${st['contest_size']:,.2f}, balance ${st['current_balance']:,.2f}")
    # 2. read the balance
    bal = float(ca.load_state()["current_balance"])
    say("2 balance", f"load_state() -> ${bal:,.2f}")
finally:
    ca.STATE_FILE, ca.STATE_LOCK_FILE = live_state, live_lock

# 3. size the order
slots = 1 if bal <= 1000 else 2
slot_usd = bal if slots == 1 else bal / 2
say("3 size", f"$1,000 tier: one position of ${slot_usd:,.2f} (no split); "
              f"at $10,000: two of $5,000")

# 4. free cash, sell to fund
open_money = 0.0
free = bal - open_money
say("4 cash", f"free ${free:,.2f}; need ${slot_usd:,.2f}; "
              f"{'covered' if free >= slot_usd else 'sell a holding to fund it'}")

# 5. spread and liquidity cap
try:
    d = json.load(urllib.request.urlopen(urllib.request.Request(
        f"https://api.kraken.com/0/public/Ticker?pair={PAIR}",
        headers={"User-Agent": "scout"}), timeout=15))
    r = list(d["result"].values())[0]
    bid, ask = float(r["b"][0]), float(r["a"][0])
    vol24 = float(r["v"][1]) * float(r["c"][0])
    spread = (ask - bid) / ((ask + bid) / 2) * 100
    cap = 0.01 * vol24
    say("5 checks", f"{PAIR} spread {spread:.3f}% (Funded charges 0.04% a side); "
                    f"24h ${vol24:,.0f}, cap 1% = ${cap:,.0f}; "
                    f"order ${slot_usd:,.0f} {'fits' if slot_usd <= cap else 'TOO BIG'}")
except Exception as exc:
    say("5 checks", f"ticker failed: {exc}")

# 6. the order
say("6 order", f"DRY RUN: would buy ${slot_usd:,.2f} of {PAIR} at market — NO ORDER SENT")
code = push_test(f"Buy {PAIR.replace('USD','')} Now", "Scout Paper (test)")
say("6 push", f"entry push to TEST topic -> HTTP {code}")

# 7. watch the exit on the last real minutes
con = sqlite3.connect("file:ohlcv_cache.db?mode=ro", uri=True)
rows = con.execute("select ts, high, low, close from ohlcv1m where pair=? "
                   "order by ts desc limit 130", (PAIR,)).fetchall()[::-1]
entry = rows[0][3]
stop = entry * (1 - STOP_PCT)
target = entry * (1 + TARGET)
say("7 watch", f"entry ${entry:.6f}, target ${target:.6f} (+1.5%), "
               f"stop ${stop:.6f} (-0.3%), clock {CLOCK} min")
cause, px = "clock", rows[-1][3]
for ts, hi, lo, cl in rows[1:]:
    if lo <= stop:
        cause, px = "stop", stop
        break
    if hi >= target:
        cause, px = "target", target
        break
say("7 exit", f"{cause} at ${px:.6f} after {(rows[-1][0]-rows[0][0])//60} min")
code = push_test(f"{PAIR.replace('USD','')} out, {cause}", "Scout Paper (test)")
say("8 push", f"exit push to TEST topic -> HTTP {code}")
say("9 switch", f"wick_rule.on exists: {Path('wick_rule.on').exists()} — must be False")
say("10 money", "no order, no Kraken call that changes anything, no money moved")
