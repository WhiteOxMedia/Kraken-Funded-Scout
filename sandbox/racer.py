"""Scout Racer — one clean contest system.

Inputs: the 4-month 1-minute tape, the real spread per coin, the tier and the
clock.  One config, one ledger per attempt.  Every attempt (pass or fail) is
written as a lesson.  State (balance, ledger, slot state) resumes after a
restart.  No old rules are inputs.
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "racer_config.json"
STATE = ROOT / "racer_state.json"
LEDGER = ROOT / "racer_ledger.jsonl"
LESSONS = ROOT / "racer_lessons.jsonl"
CHANGES = ROOT / "racer_changes.jsonl"


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _append(path, row):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def load_state():
    st = _load(STATE, {})
    if not st:
        st = {"contest_id": "racer-2026-12-15", "balance": 1000.0,
              "tier": "1k", "open_slots": [], "positions": [],
              "ledger_cursor": 0, "active": True,
              "updated": datetime.now(timezone.utc).isoformat()}
    st.setdefault("positions", [])
    st.setdefault("ledger_cursor", 0)
    return st


def save_state(st):
    st["updated"] = datetime.now(timezone.utc).isoformat()
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def market_context():
    """Today's tape summary from the sandbox database (read-only)."""
    import sqlite3
    out = {"as_of": datetime.now(timezone.utc).isoformat()}
    try:
        con = sqlite3.connect(ROOT / "sandbox.db")
        cur = con.cursor()
        row = cur.execute("SELECT MAX(ts), COUNT(*) FROM ohlcv1m").fetchone()
        out["bars"] = int(row[1] or 0)
        if row[0]:
            out["last_bar_utc"] = datetime.fromtimestamp(int(row[0]), timezone.utc).isoformat()
            last = cur.execute(
                "SELECT pair, open, close, volume FROM ohlcv1m WHERE ts=(SELECT MAX(ts) FROM ohlcv1m)"
            ).fetchall()
            out["last_prices"] = {p: float(c) for p, o, c, v in last}
            day = cur.execute(
                "SELECT AVG(close/open-1) FROM ohlcv1m WHERE ts >= ?",
                (int(row[0]) - 1440,)).fetchone()[0]
            out["last_day_mean_return"] = float(day or 0.0)
            up = cur.execute(
                "SELECT AVG(CASE WHEN close>open THEN 1.0 ELSE 0.0 END) FROM ohlcv1m WHERE ts >= ?",
                (int(row[0]) - 1440,)).fetchone()[0]
            out["last_day_up_bar_share"] = float(up or 0.0)
        con.close()
    except Exception as e:
        out["error"] = str(e)
    return out


def run_once(loop=False):
    cfg = _load(CONFIG, {})
    setting = cfg.get("active_setting", {})
    st = load_state()
    save_state(st)
    # Resume check: keep balance, ledger and slot state.  A clean racer reports
    # the state; it never resets a live contest on boot.
    _append(LEDGER, {
        "kind": "resume", "at": datetime.now(timezone.utc).isoformat(),
        "contest_id": st["contest_id"], "balance": st["balance"],
        "tier": st["tier"], "open_positions": len(st.get("positions", [])),
        "setting": setting,
    })
    print(f"racer ready: contest={st['contest_id']} balance={st['balance']} "
          f"tier={st['tier']} positions={len(st.get('positions', []))}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--interval", type=int, default=300)
    args = ap.parse_args()
    if args.loop:
        while True:
            try:
                run_once(loop=True)
            except Exception as e:
                print("racer error:", e, flush=True)
            time.sleep(args.interval)
    else:
        return run_once()


if __name__ == "__main__":
    raise SystemExit(main())
