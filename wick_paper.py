"""wick_paper.py — the wick rule on the live feed, PAPER ONLY (Dec 11).

Third tape. It never sends an order and never touches the contest account.
It reads the 1-minute bars that collect_1m.py stores, finds Anthony's setups,
and logs what it WOULD have taken with the balance it WOULD have had.

Rules logged: +0.5% thrust in one minute, buy the pullback to that bar's
midpoint within two minutes, 1.5% target, 0.3% stop ($3 at $1,000),
120-minute clock, ONE position at a time, $1,000 start, pass $1,120, fail $970.

State: wick_paper_state.json   Events: wick_paper.jsonl
Usage: python wick_paper.py --loop

THE HONEST NOTE (Dec 11). The wick rule does not pay its spread. On the
September tape with each coin's real round-trip spread it lost $0.93 a trade
on the 9 cheapest coins, and 0 of 12 contests passed. With Anthony's
two-hour cooldown it made +$0.18 a trade over the full month and -$0.22 on
the held-back half: noise around zero, not an edge. The paper book runs the
rule anyway, because a live record is the only number that is not fitted to
a tape. Do not read a good week as proof.
"""
import argparse
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import scout_push as sp

MST = ZoneInfo("America/Denver")
DB = "ohlcv_cache.db"
STATE = Path("wick_paper_state.json")
EVENTS = Path("wick_paper.jsonl")
# THE COST GATE (Dec 11): trade only coins whose round-trip spread is at
# most one third of the 0.3% stop (0.1%). Read from spread_book.py, which
# keeps the live bid-ask with a timestamp and answers with the last hour's
# median. If the book has no reading yet, the old list is used.
def _gated_pairs():
    try:
        import spread_book as sb
        return list(sb.pairs()) or ["SOLUSD", "NEARUSD"]
    except Exception:
        pass
    return ["SOLUSD", "NEARUSD", "UNIUSD", "AVAXUSD", "XRPUSD"]


PAIRS = _gated_pairs()
SIZE, COST_FRAC = 1000.0, 0.0008


def _cost(pair: str) -> float:
    """The coin's own round-trip spread as a fraction, from the live book."""
    try:
        import spread_book as sb
        return sb.round_trip(pair, COST_FRAC * 100) / 100.0
    except Exception:
        return COST_FRAC
THRUST, TARGET, STOP_PCT, CLOCK = 0.005, 0.015, 0.003, 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"balance": START, "contest": 1, "cstart": None,
                "open": None, "seen": [], "trades": 0, "passes": 0,
                "fails": 0, "record": []}


def save_state(s):
    tmp = str(STATE) + ".tmp"
    Path(tmp).write_text(json.dumps(s, indent=1), encoding="utf-8")
    Path(tmp).replace(STATE)


def push(text: str, title: str = "Scout Paper") -> int | str | None:
    """One phone push for a PAPER event. No order, no money — a note only."""
    import urllib.request
    try:
        topic = open("push_topic.txt", encoding="utf-8").read().strip()
    except Exception:
        return None
    if not topic:
        return None
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}", data=str(text).encode("utf-8"),
        headers={"Title": title, "Priority": "high", "Tags": "chart_with_upwards_trend"})
    code = None
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            code = r.status
    except Exception as exc:
        code = f"error: {exc}"
    try:
        with open("wick_paper_push.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": datetime.now(MST).isoformat(),
                                 "text": text, "title": title,
                                 "http": code}) + "\n")
    except OSError:
        pass
    return code


def log(row):
    row["at"] = datetime.now(MST).isoformat()
    with open(EVENTS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    if row.get("event") == "entry":
        push(sp.entry_text(row["pair"], row["usd"], row["entry"],
                           row["target"], row["stop"], CLOCK, paper=True))
    elif row.get("event") == "exit":
        push(sp.exit_text(row["pair"], row["cause"], row["exit_px"],
                          row["net"], row["balance"], paper=True))


def tick(s, con):
    now = int(time.time())
    # an open trade is always watched, even if its coin left the gate
    watch = list(dict.fromkeys(PAIRS + ([s["open"]["pair"]] if s["open"] else [])))
    for p in watch:
        rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                           "where pair=? and ts>? order by ts", (p, now - 4 * 3600)).fetchall()
        # check an open position first
        if s["open"] and s["open"]["pair"] == p:
            o = s["open"]
            stop = o["entry"] * (1 - STOP_PCT) - COST_FRAC * SIZE / SIZE
            target = o["entry"] * (1 + TARGET)
            for ts, op, hi, lo, cl in rows:
                if ts <= o["ts"]:
                    continue
                if lo <= stop:
                    net = (stop / o["entry"] - 1) * SIZE - SIZE * _cost(o["pair"])
                    close(s, o, net, "stop", ts, stop)
                    break
                if hi >= target:
                    net = (target / o["entry"] - 1) * SIZE - SIZE * _cost(o["pair"])
                    close(s, o, net, "target", ts, target)
                    break
                if ts - o["ts"] >= CLOCK * 60:
                    net = (cl / o["entry"] - 1) * SIZE - SIZE * _cost(o["pair"])
                    close(s, o, net, "clock", ts, cl)
                    break
        if s["open"]:
            continue
        if now < float(s.get("cooldown_until") or 0):
            continue          # Anthony: no new entry for 120 minutes after a buy
        # a setup: the newest closed thrust bar, then a pullback to its mid
        for idx in range(len(rows) - 1):
            ts, op, hi, lo, cl = rows[idx]
            if ts in s["seen"]:
                continue
            if op <= 0 or (cl - op) / op < THRUST:
                continue
            mid = (hi + lo) / 2
            for j in (idx + 1, idx + 2):
                if j < len(rows) and rows[j][3] <= mid:
                    s["seen"].append(ts)
                    s["cooldown_until"] = rows[j][0] + CLOCK * 60
                    tid = sp.trade_id(p, rows[j][0])
                    s["open"] = {"pair": p, "entry": mid, "ts": rows[j][0],
                                 "id": tid,
                                 "target": mid * (1 + TARGET),
                                 "stop": mid * (1 - STOP_PCT)}
                    log({"event": "entry", "pair": p, "entry": mid,
                         "trade_id": tid, "usd": round(s["balance"], 2),
                         "target": mid * (1 + TARGET),
                         "stop": mid * (1 - STOP_PCT),
                         "thrust_pct": round((cl - op) / op * 100, 3),
                         "contests": s["contest"], "balance": s["balance"]})
                    break
            if s["open"]:
                break
    seen_cut = now - 86400
    s["seen"] = [t for t in s["seen"] if t > seen_cut][-500:]
    save_state(s)
    try:
        open("logs/wick_paper.hb", "w").write(str(time.time()))
    except OSError:
        pass


def close(s, o, net, cause, ts, exit_px):
    s["balance"] += net
    s["trades"] += 1
    s.setdefault("record", []).append(
        {"trade_id": o.get("id"), "pair": o["pair"], "cause": cause,
         "entry": o["entry"], "exit": exit_px, "net": round(net, 2),
         "at": datetime.now(MST).isoformat()})
    s["record"] = s["record"][-200:]
    log({"event": "exit", "pair": o["pair"], "cause": cause,
         "trade_id": o.get("id"), "exit_px": exit_px,
         "net": round(net, 2), "balance": round(s["balance"], 2)})
    s["open"] = None
    if s["balance"] >= PASS:
        s["passes"] += 1
        log({"event": "PASS", "contest": s["contest"], "balance": round(s["balance"], 2)})
        s["balance"], s["contest"], s["cstart"] = START, s["contest"] + 1, None
    elif s["balance"] <= FAIL:
        s["fails"] += 1
        log({"event": "FAIL", "contest": s["contest"], "balance": round(s["balance"], 2)})
        s["balance"], s["contest"], s["cstart"] = START, s["contest"] + 1, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    con = sqlite3.connect(DB, timeout=30)
    s = load_state()
    while True:
        try:
            tick(s, con)
        except Exception as exc:
            print("tick error:", exc, flush=True)
        if not a.loop:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
