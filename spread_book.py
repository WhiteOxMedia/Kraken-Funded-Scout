"""spread_book.py — each coin's real round-trip spread, kept with a time (Dec 11).

The September tape charged 0.08% on every coin. GRASS costs 0.604% round trip
right now, so the tape was too kind. This module reads the live bid and ask for
the 40 pairs, appends the reading to spreads.jsonl, and answers with the median
of the last hour.

The gate: a coin may trade only when its round-trip spread is at most one third
of the stop. At the 0.3% stop that is 0.1%; at the 1% stop it is 0.33%.

Usage:
    python spread_book.py --read          read all 40 and store them
    python spread_book.py --gate          print the gate table
"""
import argparse
import json
import statistics
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOOK = HERE / "spreads.jsonl"
PAIRS_FILE = HERE / "pairs40.json"
STOP_PCT = 0.3          # the wick rule's stop, in percent


def pairs() -> list[str]:
    try:
        return json.loads(PAIRS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def read_one(pair: str) -> dict | None:
    try:
        req = urllib.request.Request(
            f"https://api.kraken.com/0/public/Ticker?pair={pair}",
            headers={"User-Agent": "scout"})
        d = json.load(urllib.request.urlopen(req, timeout=15))
        r = list(d["result"].values())[0]
        bid, ask = float(r["b"][0]), float(r["a"][0])
        if bid <= 0 or ask <= 0:
            return None
        one_side = (ask - bid) / ((ask + bid) / 2) * 100
        return {"pair": pair, "bid": bid, "ask": ask,
                "one_side_pct": round(one_side, 4),
                "round_trip_pct": round(one_side * 2, 4),
                "at": int(time.time())}
    except Exception:
        return None


def read_all() -> list[dict]:
    out = []
    for p in pairs():
        row = read_one(p)
        if row:
            out.append(row)
    if out:
        with open(BOOK, "a", encoding="utf-8") as fh:
            for row in out:
                fh.write(json.dumps(row) + "\n")
    return out


def last_hour() -> dict[str, float]:
    """pair -> median round-trip spread over the last hour, in percent."""
    cut = time.time() - 3600
    seen: dict[str, list[float]] = {}
    try:
        for line in open(BOOK, encoding="utf-8"):
            row = json.loads(line)
            if float(row.get("at") or 0) >= cut:
                seen.setdefault(row["pair"], []).append(float(row["round_trip_pct"]))
    except Exception:
        pass
    return {p: statistics.median(v) for p, v in seen.items() if v}


def gate(stop_pct: float = STOP_PCT) -> tuple[list, list]:
    """(passing, failing) as [(pair, round_trip_pct)], sorted by cost."""
    limit = stop_pct / 3.0
    spreads = last_hour()
    rows = sorted(spreads.items(), key=lambda kv: kv[1])
    ok = [(p, s) for p, s in rows if s <= limit]
    bad = [(p, s) for p, s in rows if s > limit]
    return ok, bad


def round_trip(pair: str, default: float = 0.08) -> float:
    """The coin's own round-trip spread, or the old 0.08% when unmeasured."""
    return last_hour().get(pair, default)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--read", action="store_true")
    ap.add_argument("--gate", action="store_true")
    a = ap.parse_args()
    if a.read:
        rows = read_all()
        print(f"read {len(rows)} pairs")
    if a.gate:
        ok, bad = gate()
        limit = STOP_PCT / 3.0
        print(f"gate: round trip <= {limit:.2f}% (one third of the {STOP_PCT}% stop)")
        print(f"PASS {len(ok)}:")
        for p, s in ok:
            print(f"  {p:<12} {s:.3f}%")
        print(f"FAIL {len(bad)}:")
        for p, s in bad:
            print(f"  {p:<12} {s:.3f}%")


if __name__ == "__main__":
    main()
