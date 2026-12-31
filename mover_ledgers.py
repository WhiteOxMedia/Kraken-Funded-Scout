"""MOVER LEDGERS — two owners, two books, never one P&L.

The Mover family produces two different things:

* BOT BRIDGE — rows in ``signals.db`` consumed and executed by the trading
  bot.  Its P&L belongs to the bot account.
* SCOUT CONTEST — rows in ``contest_trades.jsonl`` tagged with a mover route.
  Its P&L belongs to the Scout contest account.

They have different balances, sizing rules, execution, and rejection rules.
This module reads each source separately and returns them side by side.  It
never sums, averages, or otherwise combines the two books.
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONTEST_TRADES_FILE = BASE / "contest_trades.jsonl"
SIGNALS_DB_FILE = BASE / "signals.db"

# `scout_mover` is the historical producer label in the shared bridge DB.
# Ownership of every row with that label is the BOT, not the Scout contest.
BOT_MOVER_SOURCES = ("bot_mover", "scout_mover")
SCOUT_MOVER_ROUTE_PREFIXES = ("mover", "contest-mover")


def _empty(owner: str, source: str, tag: str) -> dict:
    return {
        "owner": owner,
        "source": source,
        "tag": tag,
        "signals": 0,
        "closed": 0,
        "wins": 0,
        "win_rate": None,
        "net": 0.0,
        "mean": None,
        "first": None,
        "last": None,
        "rejected": 0,
        "cancelled": 0,
        "expired": 0,
        "status": {},
        "error": None,
    }


def _finish(book: dict, closed_nets: list[float]) -> dict:
    n = len(closed_nets)
    book["closed"] = n
    book["wins"] = sum(1 for v in closed_nets if v > 0)
    book["win_rate"] = round(book["wins"] / n, 4) if n else None
    book["net"] = round(sum(closed_nets), 2)
    book["mean"] = round(sum(closed_nets) / n, 4) if n else None
    return book


def _mover_route(row: dict) -> str:
    setup = row.get("setup") if isinstance(row.get("setup"), dict) else {}
    return str(setup.get("route") or "").strip().lower().replace("_", "-")


def is_scout_mover_route(route: str) -> bool:
    route = str(route or "").strip().lower().replace("_", "-")
    return any(route.startswith(prefix) for prefix in SCOUT_MOVER_ROUTE_PREFIXES)


def scout_contest_mover(trades_path: str | Path | None = None) -> dict:
    """Read ONLY the Scout contest ledger (``contest_trades.jsonl``)."""
    book = _empty("SCOUT CONTEST", "contest_trades.jsonl",
                  "route contest_mover*")
    book["unit"] = "stamped contest closes"
    path = Path(trades_path) if trades_path else None
    nets: list[float] = []
    stamps: list[str] = []
    routes: Counter[str] = Counter()
    try:
        import live_trade_feed as _ltf
        if path is not None:
            raw = path.read_text(encoding="utf-8").splitlines()
            rows = []
            for line in raw:
                try:
                    row = json.loads(line)
                except (TypeError, ValueError):
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        else:
            rows = _ltf.load_closes(applied_only=True)
        for row in rows:
            if not isinstance(row, dict) or row.get("applied") is not True:
                continue
            if row.get("pnl_net") is None or not row.get("sold_at"):
                continue
            route = _mover_route(row)
            if not is_scout_mover_route(route):
                continue
            try:
                net = float(row["pnl_net"])
            except (TypeError, ValueError):
                continue
            nets.append(net)
            stamps.append(str(row["sold_at"]))
            routes[route] += 1
    except OSError as exc:
        book["error"] = f"contest ledger unreadable: {exc}"
        return book
    book["signals"] = len(nets)
    book["routes"] = dict(routes)
    if stamps:
        book["first"] = min(stamps)
        book["last"] = max(stamps)
    return _finish(book, nets)


def bot_bridge_mover(db_path: str | Path | None = None) -> dict:
    """Read ONLY the Bot bridge ledger (``signals.db``).

    ``scout_mover`` is retained as a legacy producer label.  The row still
    belongs to the Bot; it is not Scout contest performance.
    """
    book = _empty("BOT BRIDGE", "signals.db",
                  "legacy tag scout_mover (Bot-owned)")
    book["unit"] = "bridge signals"
    path = Path(db_path) if db_path else SIGNALS_DB_FILE
    if not path.exists():
        book["error"] = "signals.db not found"
        return book
    placeholders = ",".join("?" for _ in BOT_MOVER_SOURCES)
    try:
        con = sqlite3.connect(str(path))
        con.row_factory = sqlite3.Row
        rows = list(con.execute(
            "SELECT source, status, pnl, timestamp, closed_at "
            f"FROM signals WHERE source IN ({placeholders}) "
            "ORDER BY timestamp",
            BOT_MOVER_SOURCES,
        ))
        try:
            top_reject = con.execute(
                "SELECT execution_reason, COUNT(*) n FROM signals "
                f"WHERE source IN ({placeholders}) AND status='rejected' "
                "AND execution_reason IS NOT NULL "
                "GROUP BY execution_reason ORDER BY n DESC LIMIT 1",
                BOT_MOVER_SOURCES,
            ).fetchone()
            book["top_reject"] = (dict(top_reject) if top_reject else None)
        except sqlite3.Error:
            book["top_reject"] = None
        con.close()
    except sqlite3.Error as exc:
        book["error"] = f"signals.db unreadable: {exc}"
        return book

    nets: list[float] = []
    stamps: list[str] = []
    statuses: Counter[str] = Counter()
    sources: Counter[str] = Counter()
    for row in rows:
        status = str(row["status"] or "unknown").lower()
        statuses[status] += 1
        sources[str(row["source"] or "?")] += 1
        if row["timestamp"]:
            stamps.append(str(row["timestamp"]))
        if row["pnl"] is not None:
            try:
                nets.append(float(row["pnl"]))
            except (TypeError, ValueError):
                pass

    book["signals"] = len(rows)
    book["status"] = dict(statuses)
    book["sources"] = dict(sources)
    book["rejected"] = statuses.get("rejected", 0)
    book["cancelled"] = statuses.get("cancelled", 0)
    book["expired"] = statuses.get("expired", 0)
    if stamps:
        book["first"] = min(stamps)
        book["last"] = max(stamps)
    return _finish(book, nets)


def side_by_side(trades_path: str | Path | None = None,
                 db_path: str | Path | None = None) -> dict:
    """Return both books separately; there is deliberately no combined total."""
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "bot": bot_bridge_mover(db_path),
        "scout": scout_contest_mover(trades_path),
        "note": ("Separate accounts and execution rules. Bot bridge P&L is "
                 "never Scout contest P&L; the two books are never summed."),
    }
