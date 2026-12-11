"""wick_paper.py — the wick rule on the live feed, PAPER ONLY (Dec 11).

Third tape. It never sends an order and never touches the contest account.
It reads the 1-minute bars that collect_1m.py stores, finds Anthony's setups,
and logs what it WOULD have taken with the balance it WOULD have had.

Rules logged: +0.5% thrust in one minute, buy the pullback to that bar's
midpoint within two minutes, 1.5% target, 0.3% stop ($3 at $1,000),
120-minute clock, ONE position at a time, $1,000 start, pass $1,120, fail $970.

State: wick_paper_state.json   Events: wick_paper.jsonl
Usage: python wick_paper.py --loop
"""
import argparse
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

MST = ZoneInfo("America/Denver")
DB = "ohlcv_cache.db"
STATE = Path("wick_paper_state.json")
EVENTS = Path("wick_paper.jsonl")
PAIRS = ["FARTCOINUSD", "PUMPUSD", "FILUSD", "WIFUSD", "SOLUSD",
         "XPLUSD", "GRASSUSD", "NEARUSD"]
SIZE, COST_FRAC = 1000.0, 0.0008
THRUST, TARGET, STOP_PCT, CLOCK = 0.005, 0.015, 0.003, 120
START, PASS, FAIL = 1000.0, 1120.0, 970.0


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"balance": START, "contest": 1, "cstart": None,
                "open": None, "seen": [], "trades": 0, "passes": 0, "fails": 0}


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
        push(f"Buy {row['pair'].replace('USD', '')} Paper")
    elif row.get("event") == "exit":
        push(f"{row['pair'].replace('USD', '')} out, {row['cause']}")


def tick(s, con):
    now = int(time.time())
    for p in PAIRS:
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
                    net = (stop / o["entry"] - 1) * SIZE - SIZE * COST_FRAC
                    close(s, o, net, "stop", ts)
                    break
                if hi >= target:
                    net = (target / o["entry"] - 1) * SIZE - SIZE * COST_FRAC
                    close(s, o, net, "target", ts)
                    break
                if ts - o["ts"] >= CLOCK * 60:
                    net = (cl / o["entry"] - 1) * SIZE - SIZE * COST_FRAC
                    close(s, o, net, "clock", ts)
                    break
        if s["open"]:
            continue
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
                    s["open"] = {"pair": p, "entry": mid, "ts": rows[j][0]}
                    log({"event": "entry", "pair": p, "entry": mid,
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


def close(s, o, net, cause, ts):
    s["balance"] += net
    s["trades"] += 1
    log({"event": "exit", "pair": o["pair"], "cause": cause,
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
