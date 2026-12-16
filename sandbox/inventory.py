"""Inventory of every stored price/trade source. Read-only on the live Scout."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

LIVE = Path.home() / "Workspace" / "kraken_scout"
WS = Path(r"<WORKSPACE>")
FEEDS = WS / "scout" / "feeds"
OUT = Path(__file__).resolve().parent

KEYS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD", "ADAUSD",
        "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
WIRE = {"BTCUSD": "XBTUSD"}


def utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M")


def month(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m")


def ro(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
    con.execute("PRAGMA query_only=1")
    return con


def table_report(con, table, ts_col, scale, pair_col, want=None):
    """scale: divisor to seconds. Returns per-pair rows/range/density/monthly."""
    q = (f'SELECT {pair_col}, {ts_col} FROM "{table}"'
         + (f" WHERE {pair_col} IN ({','.join('?' * len(want))})" if want else ""))
    args = tuple(want) if want else ()
    per = defaultdict(list)
    for p, ts in con.execute(q, args):
        per[p].append(int(ts) // scale)
    out = {}
    for p, ts_list in per.items():
        ts_list.sort()
        step = min((b - a for a, b in zip(ts_list, ts_list[1:]) if b > a), default=60)
        span_sec = ts_list[-1] - ts_list[0]
        expected = max(1, span_sec / max(step, 60) + 1)
        months = defaultdict(int)
        for t in ts_list:
            months[month(t)] += 1
        out[p] = {
            "rows": len(ts_list),
            "first": utc(ts_list[0]), "last": utc(ts_list[-1]),
            "span_hours": round(span_sec / 3600, 1),
            "dens_pct": round(len(ts_list) / expected * 100, 1),
            "step_s": step,
            "months": {m: n for m, n in sorted(months.items())},
        }
    return out


TS_RE = re.compile(rb'"ts":\s*([0-9.]+)')
VOL_RE = re.compile(rb'"vol":\s*([0-9.eE+-]+)')


def scan_trades_file(path: Path, max_bytes: int | None = None):
    """Count prints, range, and distinct minutes with a print."""
    n = 0
    first = last = None
    minutes = set()
    vol_minutes = 0
    read = 0
    with path.open("rb") as fh:
        for line in fh:
            if line.startswith(b"#"):
                continue
            read += len(line)
            if max_bytes and read > max_bytes:
                break
            m = TS_RE.search(line)
            if not m:
                continue
            ts = float(m.group(1))
            n += 1
            if first is None or ts < first:
                first = ts
            if last is None or ts > last:
                last = ts
            minutes.add(int(ts // 60))
            vm = VOL_RE.search(line)
            if vm and float(vm.group(1)) > 0:
                vol_minutes += 1
    if not n:
        return None
    span_min = max(1, int((last - first) // 60) + 1)
    return {"prints": n, "first": utc(first), "last": utc(last),
            "span_h": round(span_min / 60, 1),
            "minutes_with_print": len(minutes),
            "dens_pct": round(len(minutes) / span_min * 100, 1),
            "prints_per_min": round(n / span_min, 2)}


def main():
    doc = {}

    # ---- 1-minute table (live) ----
    con = ro(LIVE / "ohlcv_cache.db")
    pairs1m = [r[0] for r in con.execute("SELECT DISTINCT pair FROM ohlcv1m ORDER BY 1")]
    doc["live_ohlcv1m"] = {
        "path": str(LIVE / "ohlcv_cache.db"), "table": "ohlcv1m",
        "unit": "1-minute OHLCV, epock seconds",
        "pairs": table_report(con, "ohlcv1m", "ts", 1, "pair"),
        "per_pair_unknown": len(pairs1m),
    }
    doc["live_ohlcv_hourly"] = {
        "path": str(LIVE / "ohlcv_cache.db"), "table": "ohlcv",
        "unit": "1-hour OHLCV, epoch milliseconds",
        "pairs": table_report(con, "ohlcv", "ts", 1000, "pair",
                              [f"{p[:-3]}/USD" for p in KEYS]),
    }
    con.close()

    # ---- signals / local ----
    con = ro(LIVE / "signals.db")
    r = con.execute("SELECT count(*), min(timestamp), max(timestamp) FROM signals").fetchone()
    by_pair = con.execute("SELECT pair, count(*) FROM signals GROUP BY pair "
                          "ORDER BY 2 DESC LIMIT 8").fetchall()
    doc["live_signals_db"] = {"path": str(LIVE / "signals.db"), "table": "signals",
                              "rows": r[0], "first": r[1], "last": r[2],
                              "top_pairs": by_pair,
                              "note": "signal rows, not price bars: no volume"}
    con.close()

    con = ro(LIVE / "scout_local.db")
    r = con.execute("SELECT count(*), min(timestamp), max(timestamp) FROM scout_tournament_winners").fetchone()
    doc["live_scout_local"] = {"path": str(LIVE / "scout_local.db"),
                               "table": "scout_tournament_winners",
                               "rows": r[0], "first": r[1], "last": r[2],
                               "note": "scan winners; prices present, no volume",
                               "trades_table_rows": con.execute(
                                   "SELECT count(*) FROM scout_challenge_trades").fetchone()[0]}
    con.close()

    # ---- contest trade log ----
    rows = []
    with (LIVE / "contest_trades.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    sold = [r.get("sold_at") for r in rows if r.get("sold_at")]
    doc["contest_trades"] = {
        "path": str(LIVE / "contest_trades.jsonl"), "rows": len(rows),
        "first": min(sold) if sold else None, "last": max(sold) if sold else None,
        "pairs": len({r.get("pair") for r in rows}),
        "has_entry_exit": True,
        "note": "round trips with entry, exit, pnl; not a continuous tape",
    }

    # ---- paper books ----
    paper = {}
    for f in sorted(LIVE.glob("paper_*.jsonl")):
        n = 0
        first = last = None
        with f.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                n += 1
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                t = d.get("at") or d.get("sold_at") or d.get("ts")
                if isinstance(t, str):
                    first = min(first, t) if first else t
                    last = max(last, t) if last else t
        paper[f.name] = {"rows": n, "first": first, "last": last}
    doc["paper_books"] = {"dir": str(LIVE), "files": paper,
                          "note": "book events and tiny seed logs, not a price tape"}

    # ---- new collector ----
    try:
        hist = json.loads((LIVE / "new_coin_history.json").read_text())
    except OSError:
        hist = {}
    con = ro(LIVE / "ohlcv_cache.db")
    collector = {}
    for p in ("BTCUSD", "ETHUSD", "ZECUSD"):
        r = con.execute("SELECT count(*), min(ts), max(ts) FROM ohlcv1m WHERE pair=?",
                        (p,)).fetchone()
        collector[p] = {"rows": r[0], "first": utc(r[1]) if r[0] else None,
                        "last": utc(r[2]) if r[0] else None,
                        "declared_first": hist.get("coins", {}).get(p, {}).get("usable_from")}
    doc["new_coin_collector"] = {"script": str(LIVE / "collect_new_coins.py"),
                                 "coins": collector,
                                 "note": "started 2026-12-13; 1m bars into ohlcv1m"}

    # ---- feed files ----
    feeds = {}
    for f in sorted(FEEDS.glob("orderflow_*.jsonl")):
        feeds[f.name] = scan_trades_file(f)
    for f in sorted((FEEDS / "live").glob("tape_*.jsonl")):
        feeds["live/" + f.name] = scan_trades_file(f)
    doc["feed_trade_files"] = feeds

    ohlc = {}
    for f in sorted(FEEDS.glob("kraken_*_ohlc*.jsonl")):
        n = 0
        first = last = None
        step = None
        with f.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                n += 1
                step = step or d.get("interval_s")
                first = min(first, d["ts"]) if first else d["ts"]
                last = max(last, d["ts"]) if last else d["ts"]
        ohlc[f.name] = {"rows": n, "step_s": step,
                        "first": utc(first) if first else None,
                        "last": utc(last) if last else None,
                        "has_volume": False}
    doc["feed_ohlc_files"] = ohlc
    con.close()

    con = ro(LIVE / "ohlcv_cache.db")
    con.close()

    (OUT / "inventory.json").write_text(json.dumps(doc, indent=1, default=str))
    print(json.dumps(doc, indent=1, default=str))


if __name__ == "__main__":
    main()
