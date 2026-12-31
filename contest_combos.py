"""CONTEST COMBO ROTATION AND SCOREBOARD (Dec 31 2026).

Every contest records the knob combo it starts on (the starting values of
the Overwatch knobs that steer entries and size).

  * pass within 7 days  -> the winning combo is KEPT for the next contest;
  * fail or past 7 days -> the next contest starts on a DIFFERENT combo.

The scoreboard keeps, per combo: contests tried, passed, days to pass,
net USD and paychecks. All state lives in contest_combo_scoreboard.json
(env override SCOUT_COMBO_SCOREBOARD); the starting knobs are written to
the Overwatch state file (env override SCOUT_OVERWATCH_STATE).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent

PASS_WINDOW_DAYS = 7.0
MAX_CONTEST_RECORDS = 200

COMBOS = (
    {"id": "A_neutral", "knobs": {"confidence_bias_points": 0.0,
                                  "goal_bias_pct": 0.0, "size_mult": 1.0}},
    {"id": "B_cautious", "knobs": {"confidence_bias_points": -1.0,
                                   "goal_bias_pct": -0.05, "size_mult": 0.9}},
    {"id": "C_aggressive", "knobs": {"confidence_bias_points": 1.0,
                                     "goal_bias_pct": 0.05, "size_mult": 1.1}},
    {"id": "D_tight_bank", "knobs": {"confidence_bias_points": -1.0,
                                     "goal_bias_pct": -0.10, "size_mult": 1.0}},
    {"id": "E_momentum", "knobs": {"confidence_bias_points": 1.0,
                                   "goal_bias_pct": 0.10, "size_mult": 0.9}},
)
COMBO_BY_ID = {c["id"]: c for c in COMBOS}


def _path() -> Path:
    value = os.environ.get("SCOUT_COMBO_SCOREBOARD")
    if value:
        return Path(value)
    try:
        # Resolve beside the contest account file: a sandboxed account
        # keeps its own scoreboard, the live account its live one.
        import contest_account as ca
        p = Path(ca.STATE_FILE)
        if p.parent != ROOT:
            return p.with_name("contest_combo_scoreboard.json")
        from live_state_guard import sandbox_dir
        sb = sandbox_dir()
        if sb is not None:
            return sb / "contest_combo_scoreboard.json"
        return p.with_name("contest_combo_scoreboard.json")
    except Exception:
        return ROOT / "contest_combo_scoreboard.json"


def _overwatch_path() -> Path:
    value = os.environ.get("SCOUT_OVERWATCH_STATE")
    if value:
        return Path(value)
    try:
        import contest_account as ca
        p = Path(ca.STATE_FILE)
        if p.parent != ROOT:
            return p.with_name("overwatch_state.json")
        from live_state_guard import sandbox_dir
        sb = sandbox_dir()
        if sb is not None:
            return sb / "overwatch_state.json"
        return p.with_name("overwatch_state.json")
    except Exception:
        return ROOT / "overwatch_state.json"


def _now_iso(now=None) -> str:
    if isinstance(now, str):
        return now
    dt = now or datetime.now(timezone.utc)
    if isinstance(dt, datetime) and dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat(timespec="seconds")


def _read() -> dict:
    try:
        doc = json.loads(_path().read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def _write(doc: dict) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(p) + f".tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    os.replace(tmp, p)


def _blank_scoreboard() -> dict:
    return {
        "version": 1,
        "updated_at": _now_iso(),
        "pass_window_days": PASS_WINDOW_DAYS,
        "combos": {
            c["id"]: {"knobs": dict(c["knobs"]), "contests_tried": 0,
                      "passed": 0, "days_to_pass": [], "net_usd": 0.0,
                      "paychecks": 0}
            for c in COMBOS
        },
        "contests": [],
    }


def _combo_stats(doc: dict, combo_id: str) -> dict:
    combos = doc.setdefault("combos", {})
    if combo_id not in combos:
        base = dict((COMBO_BY_ID.get(combo_id) or {}).get("knobs") or {})
        combos[combo_id] = {"knobs": base, "contests_tried": 0, "passed": 0,
                            "days_to_pass": [], "net_usd": 0.0,
                            "paychecks": 0}
    return combos[combo_id]


def _next_combo_id(last_id: str | None) -> str:
    ids = [c["id"] for c in COMBOS]
    if not last_id or last_id not in ids:
        return ids[0]
    return ids[(ids.index(last_id) + 1) % len(ids)]


def _seed_overwatch(combo: dict, now_iso: str) -> None:
    """Write the combo's starting knob values into the Overwatch state."""
    p = _overwatch_path()
    doc = {
        "schema": 1,
        "updated_at": now_iso,
        "handled_through": None,
        "confidence_bias_points": float(combo["knobs"]["confidence_bias_points"]),
        "goal_bias_pct": float(combo["knobs"]["goal_bias_pct"]),
        "size_mult": float(combo["knobs"]["size_mult"]),
        "adjustments": [],
        "combo": combo["id"],
    }
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(p) + f".tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    os.replace(tmp, p)


def on_new_contest(state: dict, reason: str = "user", now=None) -> dict:
    """Record the combo this contest starts on and seed its starting knobs."""
    doc = _read() or _blank_scoreboard()
    contests = doc.setdefault("contests", [])
    last = next((c for c in reversed(contests)
                 if c.get("result") != "superseded"), None)
    keep = False
    if last is not None:
        try:
            days = float(last.get("days_to_pass"))
        except (TypeError, ValueError):
            days = None
        if (last.get("result") == "passed" and days is not None
                and days <= PASS_WINDOW_DAYS
                and str(reason) in ("win", "won")):
            keep = True
    if keep:
        combo_id = str(last.get("combo") or COMBOS[0]["id"])
    else:
        combo_id = _next_combo_id(last.get("combo") if last else None)
    combo = COMBO_BY_ID.get(combo_id) or COMBOS[0]
    now_iso = _now_iso(now)
    try:
        _seed_overwatch(combo, now_iso)
    except OSError:
        pass
    rec = {
        "contest_id": str((state or {}).get("contest_id") or now_iso),
        "combo": combo_id,
        "starting_knobs": dict(combo["knobs"]),
        "tier": (state or {}).get("tier"),
        "start_balance": (state or {}).get("current_balance"),
        "started_at": now_iso,
        "reason": str(reason),
        "result": "open",
        "ended_at": None,
        "days_to_pass": None,
        "net_usd": None,
        "paychecks": 0,
    }
    contests.append(rec)
    doc["contests"] = contests[-MAX_CONTEST_RECORDS:]
    doc["updated_at"] = now_iso
    _write(doc)
    return rec


def on_contest_end(contest_id: str, result: str, *, final_balance=None,
                   start_balance=None, paychecks: int = 0,
                   started_at: str | None = None, ended_at=None,
                   now=None) -> dict | None:
    """Score a finished contest into its combo's row."""
    doc = _read() or _blank_scoreboard()
    contests = doc.setdefault("contests", [])
    rec = None
    for c in reversed(contests):
        if str(c.get("contest_id") or "") == str(contest_id or ""):
            rec = c
            break
    if rec is None:
        # a contest that started before the combo rotation existed: record it
        rec = {"contest_id": str(contest_id or ""), "combo": COMBOS[0]["id"],
               "starting_knobs": dict(COMBOS[0]["knobs"]),
               "started_at": started_at, "result": "open"}
        contests.append(rec)
    ended_iso = _now_iso(ended_at or now)
    rec["ended_at"] = ended_iso
    rec["result"] = "passed" if str(result).lower() in ("won", "win", "passed") else "failed"
    try:
        t0 = datetime.fromisoformat(str(rec.get("started_at") or ""))
        t1 = datetime.fromisoformat(ended_iso)
        if t0.tzinfo is None:
            t0 = t0.replace(tzinfo=t1.tzinfo or timezone.utc)
        if t1.tzinfo is None:
            t1 = t1.replace(tzinfo=timezone.utc)
        rec["days"] = round(max(0.0, (t1 - t0).total_seconds() / 86400.0), 3)
    except (TypeError, ValueError):
        rec["days"] = None
    rec["days_to_pass"] = rec.get("days") if rec["result"] == "passed" else None
    try:
        sb = float(start_balance if start_balance is not None
                   else (rec.get("start_balance") or 0.0))
        fb = float(final_balance) if final_balance is not None else None
        rec["net_usd"] = round(fb - sb, 2) if (fb is not None and sb) else None
    except (TypeError, ValueError):
        rec["net_usd"] = None
    rec["paychecks"] = int(paychecks or 0)
    st = _combo_stats(doc, str(rec.get("combo") or COMBOS[0]["id"]))
    st["contests_tried"] = int(st.get("contests_tried") or 0) + 1
    if rec["result"] == "passed":
        st["passed"] = int(st.get("passed") or 0) + 1
        if rec.get("days_to_pass") is not None:
            st.setdefault("days_to_pass", []).append(rec["days_to_pass"])
    if rec.get("net_usd") is not None:
        st["net_usd"] = round(float(st.get("net_usd") or 0.0) + rec["net_usd"], 2)
    st["paychecks"] = int(st.get("paychecks") or 0) + rec["paychecks"]
    doc["contests"] = contests[-MAX_CONTEST_RECORDS:]
    doc["updated_at"] = ended_iso
    _write(doc)
    return rec


def record_paycheck(contest_id: str, count: int = 1, now=None) -> None:
    """Add paychecks to the contest's combo row (funded settlement calls it)."""
    doc = _read()
    if not doc:
        return
    for rec in reversed(doc.get("contests") or []):
        if str(rec.get("contest_id") or "") == str(contest_id or ""):
            rec["paychecks"] = int(rec.get("paychecks") or 0) + int(count)
            st = _combo_stats(doc, str(rec.get("combo") or COMBOS[0]["id"]))
            st["paychecks"] = int(st.get("paychecks") or 0) + int(count)
            doc["updated_at"] = _now_iso(now)
            _write(doc)
            return


def scoreboard_summary() -> dict:
    """Compact per-combo table for reports (combos tried, passed, days, net)."""
    doc = _read()
    rows = []
    for cid, st in sorted((doc.get("combos") or {}).items()):
        days = st.get("days_to_pass") or []
        rows.append({
            "combo": cid,
            "knobs": st.get("knobs"),
            "contests_tried": int(st.get("contests_tried") or 0),
            "passed": int(st.get("passed") or 0),
            "days_to_pass": (round(sum(days) / len(days), 3) if days else None),
            "net_usd": round(float(st.get("net_usd") or 0.0), 2),
            "paychecks": int(st.get("paychecks") or 0),
        })
    return {"updated_at": doc.get("updated_at"), "combos": rows,
            "contests": doc.get("contests") or []}


def init_from_live(account: dict, now=None) -> dict:
    """First scoreboard for the running live contest (no invented numbers)."""
    doc = _read()
    if doc and doc.get("contests"):
        return doc
    doc = _blank_scoreboard()
    cid = str((account or {}).get("contest_id") or "")
    start = float((account or {}).get("contest_size") or 0.0)
    bal = float((account or {}).get("current_balance") or 0.0)
    combo = COMBOS[0]
    rec = {
        "contest_id": cid,
        "combo": combo["id"],
        "starting_knobs": dict(combo["knobs"]),
        "tier": (account or {}).get("tier"),
        "start_balance": start,
        "started_at": cid or None,
        "reason": "first_combo_scoreboard",
        "result": "open",
        "ended_at": None,
        "days_to_pass": None,
        "net_usd": round(bal - start, 2) if start else None,
        "paychecks": 0,
    }
    doc["contests"].append(rec)
    st = _combo_stats(doc, combo["id"])
    st["contests_tried"] = 1
    st["net_usd"] = rec["net_usd"] or 0.0
    doc["updated_at"] = _now_iso(now)
    _write(doc)
    return doc
