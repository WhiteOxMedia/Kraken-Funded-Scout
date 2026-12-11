"""One read-only place for the three true money records.

Real Kraken spot, contest practice and the separate bot bucket never add
together.  The contest balance is the practice truth.  Its ledger is the
explanation, not a second balance, so a residual is shown instead of hidden.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIGNALS_DB = ROOT / "signals.db"
CONTEST_LEDGER = ROOT / "contest_trades.jsonl"
CONTEST_STATE = ROOT / "contest_account.json"


def _load_json(path: Path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _read_contest_ledger() -> list[dict]:
    rows: list[dict] = []
    try:
        with open(CONTEST_LEDGER, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except Exception:
        pass
    return rows


def _is_fake(row: dict) -> bool:
    return str(row.get("pair") or "").upper().startswith("FAKE")


def _row_key(row: dict) -> tuple:
    return (row.get("pair"), row.get("sold_at"), row.get("entry"),
            row.get("exit"), row.get("size"))


def contest_truth() -> dict:
    """Contest practice: ONE owner (Dec 11).

    `contest_account.contest_ledger()` is the only read of the contest's
    balance, size, high and ledger count. This function does not re-derive
    them: a second derivation is how the console came to disagree with the
    contest (it showed $5,000 and 0 rows while the contest was $1,000 with
    3,412 rows).
    """
    try:
        import contest_account as _ca
        return _ca.contest_ledger()
    except Exception as exc:                # noqa: BLE001 - never fabricate money
        return {"error": f"contest_account unavailable: {exc}",
                "balance": None, "contest_size": None, "contest_high": None,
                "rows": None, "ledger_net": None, "residual": None,
                "recent": [], "excluded_fake": 0, "excluded_duplicate": 0,
                "excluded_fake_usd": 0.0, "excluded_duplicate_usd": 0.0}


def _contest_truth_legacy() -> dict:
    """RETIRED Dec 11: kept only as the record of the second derivation."""
    state = _load_json(CONTEST_STATE)
    start = str(state.get("contest_id") or "")
    size = float(state.get("contest_size") or 0.0)
    balance = float(state.get("current_balance") or 0.0)
    high = float(state.get("contest_high") or 0.0)
    rows = _read_contest_ledger()
    recent = [r for r in rows if not start or str(r.get("sold_at") or "") >= start]
    clean: list[dict] = []
    fake: list[dict] = []
    duplicate: list[dict] = []
    seen: set = set()
    for row in recent:
        if _is_fake(row):
            fake.append(row)
            continue
        key = _row_key(row)
        if key in seen:
            duplicate.append(row)
            continue
        seen.add(key)
        clean.append(row)

    def _net(rs):
        return round(sum(float(r.get("pnl_net") or 0.0) for r in rs), 2)

    return {
        "contest_id": start,
        "contest_size": round(size, 2),
        "balance": round(balance, 2),
        "contest_high": round(high, 2),
        "balance_net": round(balance - size, 2),
        "ledger_net": _net(clean),
        "residual": round((balance - size) - _net(clean), 2),
        "rows": len(clean),
        "excluded_fake": len(fake),
        "excluded_duplicate": len(duplicate),
        "excluded_fake_usd": _net(fake),
        "excluded_duplicate_usd": _net(duplicate),
        "recent": [
            {"pair": str(r.get("pair") or "?"),
             "pnl_net": round(float(r.get("pnl_net") or 0.0), 2),
             "sold_at": str(r.get("sold_at") or "")}
            for r in clean[-5:]
        ],
    }


def signals_truth() -> dict:
    """The old signals ledger: clean rows and the classes kept out of them."""
    clean: list[dict] = []
    manual: list[dict] = []
    no_id: list[dict] = []
    duplicate: list[dict] = []
    try:
        con = sqlite3.connect(f"file:{SIGNALS_DB}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        rows = [dict(r) for r in con.execute(
            "select signal_id, pair, source, closed_at, pnl, entry_price "
            "from signals where status='closed' order by closed_at")]
        con.close()
    except Exception:
        rows = []
    seen: set = set()
    for row in rows:
        if row.get("source") == "manual_registration":
            manual.append(row)
            continue
        if not str(row.get("signal_id") or "").strip():
            no_id.append(row)
            continue
        key = (row.get("pair"), row.get("closed_at"), row.get("pnl"),
               row.get("entry_price"))
        if key in seen:
            duplicate.append(row)
            continue
        seen.add(key)
        clean.append(row)

    def _sum(rs):
        return round(sum(float(r.get("pnl") or 0.0) for r in rs), 2)

    return {
        "clean_count": len(clean),
        "clean_net": _sum(clean),
        "manual_count": len(manual),
        "manual_net": _sum(manual),
        "no_id_count": len(no_id),
        "no_id_net": _sum(no_id),
        "duplicate_count": len(duplicate),
        "duplicate_net": _sum(duplicate),
        "manual": [
            {"pair": str(r.get("pair") or "?"),
             "pnl": round(float(r.get("pnl") or 0.0), 2),
             "closed_at": str(r.get("closed_at") or "")}
            for r in manual[-4:]
        ],
        "recent": [
            {"pair": str(r.get("pair") or "?"),
             "pnl": round(float(r.get("pnl") or 0.0), 2),
             "closed_at": str(r.get("closed_at") or "")}
            for r in clean[-5:]
        ],
    }


def bot_truth() -> dict:
    """The bot's own 5% bucket.  It is never added to either other record."""
    try:
        con = sqlite3.connect(f"file:{SIGNALS_DB}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        row = con.execute(
            "select count(*) n, coalesce(sum(pnl),0) net from signals "
            "where source='bot_strategy' and status='closed'").fetchone()
        con.close()
    except Exception:
        row = None
    return {
        "trades": int(row["n"]) if row else 0,
        "net": round(float(row["net"]), 2) if row else 0.0,
        "size_frac": 0.05,
        "note": "5% bucket — separate from Kraken spot and contest practice",
    }


if __name__ == "__main__":
    print(json.dumps({"contest": contest_truth(), "signals": signals_truth(),
                      "bot": bot_truth()}, indent=1))
