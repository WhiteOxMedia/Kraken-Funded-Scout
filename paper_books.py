"""paper_books.py — two paper books on the live feed (Dec 11).

BOOK A, Anthony's wick: 0.5% thrust, pullback to the midpoint, 1.5% target,
0.3% stop, 120-minute clock, 2-hour cooldown.
BOOK B, big moves: 2% thrust, pullback to the midpoint, 4% target, 0.5% stop,
120-minute clock, 2-hour cooldown, no skip filter.

Both: all 40 coins, the coin's real round-trip spread, all in, one position,
one push per event, titled "Scout Paper A" or "Scout Paper B", same three lines.
Each book keeps its own state file, so a restart keeps both.
No order, no money: this is a record.
"""
import argparse
import json
import sqlite3
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import scout_push as sp
import spread_book as sb

MST = ZoneInfo("America/Denver")
DB = "ohlcv_cache.db"
START = 1000.0

BOOKS = {
    "A": {"title": "Scout Paper A", "thrust": 0.005, "target": 0.015,
          "stop": 0.003, "clock": 120, "cooldown": 120,
          "state": Path("paper_a_state.json"), "events": Path("paper_a.jsonl")},
    "B": {"title": "Scout Paper B", "thrust": 0.02, "target": 0.04,
          "stop": 0.005, "clock": 120, "cooldown": 120,
          "state": Path("paper_b_state.json"), "events": Path("paper_b.jsonl")},
    # BOOK C, the real breakout (Dec 11): the thrust bar must close above the
    # highest high of the previous 30 minutes, and the pullback must hold at or
    # above that level. Target is max(5x the coin's spread, 1.5%).
    "C": {"title": "Scout Paper C", "thrust": 0.005, "target": 0.015,
          "stop": 0.003, "clock": 120, "cooldown": 120, "breakout": True,
          "state": Path("paper_c_state.json"), "events": Path("paper_c.jsonl")},
}


def load(cfg):
    try:
        return json.loads(cfg["state"].read_text(encoding="utf-8"))
    except Exception:
        return {"balance": START, "contest": 1, "cstart": None, "open": None,
                "seen": [], "trades": 0, "passes": 0, "fails": 0,
                "cooldown_until": 0, "record": [], "started": time.time()}


def save(cfg, s):
    tmp = str(cfg["state"]) + ".tmp"
    Path(tmp).write_text(json.dumps(s, indent=1), encoding="utf-8")
    Path(tmp).replace(cfg["state"])


def push(text: str, title: str) -> int | str | None:
    try:
        topic = open("push_topic.txt", encoding="utf-8").read().strip()
    except Exception:
        return None
    if not topic:
        return None
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}", data=str(text).encode("utf-8"),
        headers={"Title": title, "Priority": "high"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            code = r.status
    except Exception as exc:
        code = f"error: {exc}"
    try:
        with open("paper_push.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": datetime.now(MST).isoformat(),
                                 "title": title, "text": text,
                                 "http": code}) + "\n")
    except OSError:
        pass
    return code


def log(cfg, row):
    row["at"] = datetime.now(MST).isoformat()
    with open(cfg["events"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    if row.get("event") == "entry":
        push(sp.short_entry(row["pair"]), cfg["title"])
    elif row.get("event") == "exit":
        push(sp.short_exit(row["pair"]), cfg["title"])


def cost(pair: str) -> float:
    return sb.round_trip(pair, 0.08) / 100.0


def close(cfg, s, o, net, cause, ts, exit_px):
    s["balance"] += net
    s["trades"] += 1
    s.setdefault("record", []).append(
        {"trade_id": o.get("id"), "pair": o["pair"], "cause": cause,
         "entry": o["entry"], "exit": exit_px, "net": round(net, 2),
         "at": datetime.now(MST).isoformat()})
    s["record"] = s["record"][-500:]
    log(cfg, {"event": "exit", "pair": o["pair"], "cause": cause,
              "trade_id": o.get("id"), "exit_px": exit_px,
              "net": round(net, 2), "balance": round(s["balance"], 2)})
    s["open"] = None
    if s["balance"] >= START * 1.12:
        s["passes"] += 1
        log(cfg, {"event": "PASS", "contest": s["contest"],
                  "balance": round(s["balance"], 2)})
        s["balance"], s["contest"] = START, s["contest"] + 1
    elif s["balance"] <= START * 0.97:
        s["fails"] += 1
        log(cfg, {"event": "FAIL", "contest": s["contest"],
                  "balance": round(s["balance"], 2)})
        s["balance"], s["contest"] = START, s["contest"] + 1


def tick(key: str, con, now=None):
    cfg = BOOKS[key]
    s = load(cfg)
    now = int(now or time.time())
    watch = list(dict.fromkeys(sb.pairs() + ([s["open"]["pair"]] if s["open"] else [])))
    for p in watch:
        rows = con.execute("select ts, open, high, low, close from ohlcv1m "
                           "where pair=? and ts>? order by ts",
                           (p, now - 4 * 3600)).fetchall()
        if s["open"] and s["open"]["pair"] == p:
            o = s["open"]
            stop = o["entry"] * (1 - cfg["stop"])
            target = o["entry"] * (1 + float(o.get("target_pct") or cfg["target"]))
            for ts, op, hi, lo, cl in rows:
                if ts <= o["ts"]:
                    continue
                if lo <= stop:
                    close(cfg, s, o, (stop / o["entry"] - 1) * s["balance"]
                          - s["balance"] * cost(p), "stop", ts, stop)
                    break
                if hi >= target:
                    close(cfg, s, o, (target / o["entry"] - 1) * s["balance"]
                          - s["balance"] * cost(p), "target", ts, target)
                    break
                if ts - o["ts"] >= cfg["clock"] * 60:
                    close(cfg, s, o, (cl / o["entry"] - 1) * s["balance"]
                          - s["balance"] * cost(p), "clock", ts, cl)
                    break
        if s["open"] or now < float(s.get("cooldown_until") or 0):
            continue
        for idx in range(len(rows) - 1):
            ts, op, hi, lo, cl = rows[idx]
            if ts in s["seen"] or op <= 0:
                continue
            if (cl - op) / op < cfg["thrust"]:
                continue
            level = None
            if cfg.get("breakout"):
                if idx < 30:
                    continue
                level = max(r[2] for r in rows[idx - 30:idx])
                if cl <= level:          # a spike, not a breakout
                    continue
            mid = (hi + lo) / 2
            for j in (idx + 1, idx + 2):
                if level is not None and (rows[j][3] < level or rows[j][4] < level):
                    continue                 # the broken level did not hold
                if j < len(rows) and rows[j][3] <= mid:
                    s["seen"].append(ts)
                    # ANTHONY'S CORRECTION (Dec 11): he enters when the push
                    # fires, not at the wick midpoint. push_at is the stamp the
                    # push is sent; the fill is the first price after it. The
                    # midpoint is kept for comparison only, and the clock
                    # starts at push_at.
                    push_at = rows[j][0]
                    nxt = rows[j + 1] if j + 1 < len(rows) else None
                    fill = float(nxt[1]) if nxt else float(rows[j][4])
                    tid = sp.trade_id(p, push_at)
                    tgt = cfg["target"]
                    if cfg.get("breakout"):
                        tgt = max(5.0 * cost(p), cfg["target"])
                    s["open"] = {"pair": p, "entry": fill, "midpoint": mid,
                                 "target_pct": tgt,
                                 "push_at": push_at, "ts": push_at,
                                 "fill_source": "next open" if nxt else "last close",
                                 "id": tid}
                    s["cooldown_until"] = push_at + cfg["cooldown"] * 60
                    log(cfg, {"event": "entry", "pair": p, "entry": fill,
                              "midpoint": mid, "push_at": push_at,
                              "trade_id": tid, "usd": round(s["balance"], 2),
                              "target": fill * (1 + tgt),
                              "stop": fill * (1 - cfg["stop"]),
                              "contests": s["contest"],
                              "balance": round(s["balance"], 2)})
                    break
            if s["open"]:
                break
    cut = now - 86400
    s["seen"] = [t for t in s["seen"] if t > cut][-500:]
    save(cfg, s)
    try:
        open(f"logs/paper_{key}.hb", "w").write(str(time.time()))
    except OSError:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    con = sqlite3.connect(DB, timeout=30)
    while True:
        for key in BOOKS:
            try:
                tick(key, con)
            except Exception as exc:
                print(f"{key} tick error: {exc}", flush=True)
        if not a.loop:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
