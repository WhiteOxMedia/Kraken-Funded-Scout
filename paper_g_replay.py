"""paper_g_replay.py — the calibrated Book G on stored minutes (Dec 13).

Runs the real book code (paper_books.tick) with G's live config through
Sep 3 - Oct 3, 2026, the one dense month on the tape. Three runs:

    require  -$3.00   the book as built
    require  -$1.50   the tighter stop beside it
    invert   -$3.00   takes only the set ups the rising rule refuses, so the
                      money those skipped entries would have made can be counted

Only the state and event files are redirected (temp folder), the phone stays
off, and the book may not dissolve at 20 trades or 30 days.

Usage:
    python paper_g_replay.py --stop 3.00
    python paper_g_replay.py --stop 3.00 --rise invert
"""
import argparse
import collections
import json
import sqlite3
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import paper_books as pb
from paper_baseline_replay import END, START, Tape, spread_snapshot

DB = "ohlcv_cache.db"
TMP = Path(tempfile.gettempdir()) / "g_calibrated"
TMP.mkdir(parents=True, exist_ok=True)


def run(stop_usd: float, rise: str = "require", out: str | None = None) -> dict:
    tag = f"G_{rise}_{stop_usd:.2f}".replace(".", "")
    cfg = dict(pb.BOOKS["G"])                  # the live config, the live code
    cfg["net_stop"] = float(stop_usd)
    cfg["net_target"] = 2.00
    cfg["rise_mode"] = rise
    cfg["rise_lookback"] = 2
    cfg["state"] = TMP / f"{tag}_state.json"
    cfg["events"] = TMP / f"{tag}.jsonl"
    for f in (cfg["state"], cfg["events"]):
        if f.exists():
            f.unlink()
    cfg["state"].write_text(json.dumps(
        {"balance": 1000.0, "contest": 1, "cstart": None, "seen": [], "open": None,
         "trades": 0, "passes": 0, "fails": 0, "cooldown_until": 0, "record": [],
         "started": START}), encoding="utf-8")
    pb.BOOKS["G"] = cfg
    pb.PUSH_LOG = TMP / f"{tag}_push.jsonl"
    if pb.PUSH_LOG.exists():
        pb.PUSH_LOG.unlink()
    pb.COUNT_FROM_PUSH = True
    pb.END_TRADES = 10 ** 9          # the dissolve is a separate, tested rule
    pb.END_DAYS = 10 ** 6
    pb.beat = lambda k: None

    latest = spread_snapshot()
    pb.sb.round_trip = lambda pair, default=0.08: (
        latest[pair]["round_trip_pct"] if pair in latest else default)

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    h = Tape(con, START, END)
    t0 = time.time()
    for t in range(START + 300, END, 60):
        h.now = t
        pb.tick("G", h, now=t)
        if (t - START) % 86400 < 60:
            print(f"  {tag} {datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d} "
                  f"elapsed {time.time() - t0:.0f}s", flush=True)
    con.close()

    s = json.loads(cfg["state"].read_text(encoding="utf-8"))
    rows = [r for r in (s.get("record") or []) if "net" in r]
    ev = []
    try:
        ev = [json.loads(l) for l in cfg["events"].read_text(encoding="utf-8").splitlines()]
    except OSError:
        pass
    kinds = collections.Counter(e.get("event") for e in ev)
    nets = [float(r["net"]) for r in rows]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n <= 0]
    avg_w = statistics.mean(wins) if wins else 0.0
    avg_l = statistics.mean(losses) if losses else 0.0
    span = avg_w + abs(avg_l)
    res = {
        "book": "G",
        "rise": rise,
        "stop_usd": round(float(stop_usd), 2),
        "net_target_usd": 2.00,
        "closed_trades": len(nets),
        "open_at_end": (s.get("open") or {}).get("pair"),
        "net_pnl_usd": round(sum(nets), 2),
        "win_rate_pct": round(100.0 * len(wins) / len(nets), 1) if nets else 0.0,
        "biggest_loss_usd": round(min(nets), 2) if nets else 0.0,
        "avg_win_usd": round(avg_w, 2),
        "avg_loss_usd": round(avg_l, 2),
        "wins_needed_per_100": (round(100.0 * abs(avg_l) / span, 1) if span else None),
        "buy_pushes": sum(1 for r in rows if r.get("pushed") is True),
        "exits": dict(collections.Counter(r.get("cause") for r in rows)),
        "skips": {k: v for k, v in kinds.items()
                  if str(k).startswith("skip")},
        "coins_traded": sorted({r.get("pair") for r in rows if r.get("pair")}),
        "balance_left": round(float(s["balance"]), 2),
        "contests": (s.get("passes") or 0) + (s.get("fails") or 0),
        "window": {"start": START, "end": END},
        "secs": round(time.time() - t0, 1),
    }
    print(json.dumps(res), flush=True)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stop", type=float, default=3.00)
    ap.add_argument("--rise", choices=("require", "invert"), default="require")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    run(a.stop, a.rise, a.out)
