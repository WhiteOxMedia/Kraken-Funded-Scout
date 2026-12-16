"""WEEKLY OVERWATCH GATE LEARNING — the two console plates as feedback.

This is NOT a buy filter (the buy-filter test failed and is recorded in
`FAILED_IDEAS.md`).  It is a weekly feedback loop for Overwatch:

  1. Read the existing auto-adjust telemetry journal and the popup suppression
     ledger READ ONLY.  Dedupe each 4-hour rotation window to its MAX-B
     snapshot.  For every gate, count the windows where the gate refused a
     trade and hindsight says the trade would have paid (P_g), against the
     base rate of all windows (P / B).  Keep the payer ratio r = P / B of
     every window too.
  2. When one gate's would-be-payer share is clearly worse than the base rate
     for enough windows, propose ONE change for that gate: loosen or tighten.
     One gate, one change at a time.  The proposal states its sample size and
     the gap.
  3. Test that one change on BOTH HALVES of the ledger tape (the popup
     suppression ledger priced against the read-only OHLCV cache, split at
     its time midpoint).  Accept ONLY if money goes UP on both halves against
     the current gate rule.  If it fails, keep the gate as is.
  4. Log every decision on ONE line: date, gate, change, numbers,
     accepted/rejected.  The line is stored as one JSON object per line and
     carries a readable `line` field.
  5. Write the latest proposal and recent decisions to
     `overwatch_gate_learning.json` so the console can show the loop inside
     the Gate quality dropdown.

The loop writes only its own state/log files.  A live rule file
(`climb_rules.json` for the climb gates, `overwatch_gate_rules.json` for every
accepted change) is touched ONLY after the both-halves test passes.
"""
from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import sys
import threading
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TELEMETRY_PATH = ROOT / "artifacts" / "auto_adjust" / "telemetry.jsonl"
LEDGER_PATHS = (
    ROOT / "popup_suppressions.jsonl",
    ROOT / "popup_suppressions.archive.jsonl",
)
OHLCV_PATH = ROOT / "ohlcv_cache.db"
STATE_PATH = ROOT / "overwatch_gate_learning.json"
DECISIONS_PATH = ROOT / "overwatch_gate_decisions.jsonl"
RULES_PATH = ROOT / "overwatch_gate_rules.json"
CLIMB_RULES_PATH = ROOT / "climb_rules.json"
CONSOLE_STATE_PATH = ROOT / "console_state.json"

# ── the weekly bar (documented, one place) ─────────────────────────────
LOOKBACK_DAYS = 7
GAP_MIN = 0.05             # 5 percentage points away from the base rate
MIN_WINDOWS = 20           # enough windows before a gate can be called worse
MIN_BURIALS = 20           # enough refused trades behind those windows
LOW_WINDOW_SHARE = 0.50    # tighten trigger: most windows below base r - gap

# ── the tape-pricing model (read-only OHLCV; representative $1,000) ─────
STAKE_USD = 1000.0
GOAL_PCT = 1.5
STOP_PCT = 0.75
COST_PCT = 0.52            # round-trip cost, percentage points
HORIZON_H = 7
STEP_PCT_POINTS = 2.0      # generic gate bar step (quick/floor points)
CUSHION_STEP = 0.10        # 10% relative step for climb gate parameters

CLIMB_GATES = ("climb-clearance", "climb-er", "climb-floor")
CLIMB_PARAM = {
    "climb-clearance": ("tide_mult", "clearance multiplier"),
    "climb-er": ("er_chop_pctile", "ER chop bar"),
    "climb-floor": ("floor_cushion", "floor cushion"),
}
CLIMB_DEFAULTS = {
    "tide_mult": {"RISING": 1.5, "FLAT": 2.0, "OUT": 3.0},
    "er_chop_pctile": 30.0,
    "er_tide_ease": 10.0,
    "er_tide_tighten": 10.0,
    "squeeze_pctile": 30.0,
    "floor_cushion": {"rising": 0.5, "flat": 1.0, "sinking": 1.5},
    "floor_max_goal_x": 3.0,
}
CONSOL_STATE_DEFAULT_STRICTNESS = 1.0

_LOCK = threading.RLock()


# ── small safe readers ─────────────────────────────────────────────────
def _iv(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 0
    return int(v) if math.isfinite(float(v)) else 0


def _fv(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _parse_ts(v):
    if isinstance(v, datetime):
        t = v
    else:
        try:
            t = datetime.fromisoformat(str(v or ""))
        except (TypeError, ValueError):
            return None
    if t.tzinfo is None:
        t = t.astimezone()
    return t


def _now_aware(now=None):
    if now is None:
        return datetime.now().astimezone()
    if isinstance(now, str):
        t = _parse_ts(now)
        return t or datetime.now().astimezone()
    if now.tzinfo is None:
        return now.astimezone()
    return now


def _read_json(path, default=None):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else default
    except Exception:
        return default


def _read_jsonl(path):
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    out.append(row)
    except OSError:
        pass
    return out


def _write_json_atomic(path, doc):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(doc, indent=2, default=str) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def _iso_week(now: datetime) -> str:
    cal = now.isocalendar()
    return f"{cal[0]}-W{cal[1]:02d}"


# ── 1. weekly telemetry statistics (read only) ─────────────────────────
def rotation_windows(events, now=None, days=LOOKBACK_DAYS):
    """Deduped rotation windows in the trailing ``days`` READ ONLY.

    A rotation re-emits on every apply/queue/refuse re-evaluation.  Each
    rotation contributes its MAX-B snapshot once (ties: latest timestamp).
    Windows with zero burials are the hook's pad, not data.
    """
    now = _now_aware(now)
    cutoff = now - timedelta(days=max(1, int(days)))
    best = {}
    for ev in events or []:
        if not isinstance(ev, dict) or ev.get("event") != "auto_adjust":
            continue
        ts = _parse_ts(ev.get("timestamp"))
        if ts is None or ts < cutoff or ts > now + timedelta(minutes=5):
            continue
        per_gate = ev.get("per_gate")
        per_gate = per_gate if isinstance(per_gate, list) else []
        rows = []
        for g in per_gate:
            if not isinstance(g, dict) or not g.get("gate"):
                continue
            b = _iv(g.get("B_g"))
            p = _iv(g.get("P_g"))
            rows.append({"gate": str(g.get("gate")), "burials": b,
                         "payers": p})
        b_tot = sum(r["burials"] for r in rows)
        p_tot = sum(r["payers"] for r in rows)
        if b_tot == 0 and p_tot == 0:
            b_tot = _iv(ev.get("B"))
            p_tot = _iv(ev.get("P"))
        if b_tot <= 0:
            continue
        rid = str(ev.get("rotation_id") or "")
        if not rid:
            rid = ts.isoformat()
        prev = best.get(rid)
        if prev is None or b_tot > prev["burials"] or (
                b_tot == prev["burials"] and ts > prev["ts"]):
            best[rid] = {"rotation_id": rid, "ts": ts,
                         "burials": b_tot, "payers": p_tot,
                         "per_gate": rows}
    out = sorted(best.values(), key=lambda w: w["ts"])
    for w in out:
        w["r"] = w["payers"] / w["burials"] if w["burials"] else 0.0
    return out


def compute_weekly_stats(events, now=None, days=LOOKBACK_DAYS):
    """Per-gate would-be-payer shares against the base rate of all windows.

    Base share = total would-be payers / total burials in the week.
    Each gate row carries the windows it was active in, the windows where it
    refused a trade that would have paid, its payer share, and the gap to the
    base rate.  Every rotation window also carries r = P / B so the window
    plate's ratio is part of the same weekly record.
    """
    now = _now_aware(now)
    windows = rotation_windows(events, now=now, days=days)
    total_b = sum(w["burials"] for w in windows)
    total_p = sum(w["payers"] for w in windows)
    paid_windows = sum(1 for w in windows if w["payers"] > 0)
    base_share = (total_p / total_b) if total_b else 0.0
    base_window_share = (paid_windows / len(windows)) if windows else 0.0
    mean_r = (sum(w["r"] for w in windows) / len(windows)) if windows else 0.0
    low_bar = base_share - GAP_MIN
    low_windows = [w for w in windows if w["r"] < low_bar]
    gates = {}
    for w in windows:
        for row in w["per_gate"]:
            if row["burials"] <= 0:
                continue
            s = gates.setdefault(row["gate"], {
                "gate": row["gate"], "windows": 0, "paid_windows": 0,
                "would_pay_windows": 0, "burials": 0, "payers": 0,
            })
            s["windows"] += 1
            if row["payers"] > 0:
                s["paid_windows"] += 1
                s["would_pay_windows"] += 1
            s["burials"] += row["burials"]
            s["payers"] += row["payers"]
    for gate, s in gates.items():
        s["payer_share"] = s["payers"] / s["burials"] if s["burials"] else 0.0
        s["window_share"] = (s["paid_windows"] / s["windows"]
                             if s["windows"] else 0.0)
        s["gap"] = s["payer_share"] - base_share
        s["window_gap"] = s["window_share"] - base_window_share
    ranked = sorted(
        gates.values(),
        key=lambda s: (-s["gap"], -s["payers"], -s["burials"], s["gate"]))
    return {
        "week": _iso_week(now),
        "generated_at": now.isoformat(),
        "lookback_days": int(days),
        "from": (now - timedelta(days=max(1, int(days)))).isoformat(),
        "to": now.isoformat(),
        "windows": len(windows),
        "paid_windows": paid_windows,
        "burials": total_b,
        "payers": total_p,
        "base_share": round(base_share, 6),
        "base_r": round(base_share, 6),
        "base_window_share": round(base_window_share, 6),
        "mean_window_r": round(mean_r, 6),
        "low_r_bar": round(low_bar, 6),
        "low_windows": len(low_windows),
        "low_window_share": (round(len(low_windows) / len(windows), 6)
                             if windows else 0.0),
        "gate_rows": ranked,
        "gates": {g["gate"]: g for g in ranked},
    }


# ── 2. one gate, one change ────────────────────────────────────────────
def _change_spec(gate: str, action: str):
    """The one concrete change proposed for a gate."""
    if gate in CLIMB_GATES:
        param, label = CLIMB_PARAM[gate]
        factor = (1.0 - CUSHION_STEP) if action == "loosen" \
            else (1.0 + CUSHION_STEP)
        return {"parameter": param, "factor": round(factor, 4),
                "step_pts": None,
                "change": f"{action} {label} x{factor:.2f}"}
    step = STEP_PCT_POINTS if action == "loosen" else -STEP_PCT_POINTS
    # The generic gate bar moves by 2 pts on the refusal margin.
    return {"parameter": "gate_bar", "factor": None,
            "step_pts": abs(STEP_PCT_POINTS),
            "bar_delta": -STEP_PCT_POINTS if action == "loosen"
            else STEP_PCT_POINTS,
            "change": (f"{action} gate bar "
                       f"{'-' if action == 'loosen' else '+'}"
                       f"{abs(STEP_PCT_POINTS):.1f} pts")}


def choose_proposal(stats, min_windows=MIN_WINDOWS,
                    min_burials=MIN_BURIALS, gap_min=GAP_MIN):
    """Pick the ONE gate change this week, or None.

    A gate qualifies when its sample is large enough and its would-be-payer
    share differs from the base rate by at least ``gap_min``.  Above base
    means the gate refuses more would-have-paid candidates than the funnel
    base: LOOSEN.  Below base means its refusals are cleaner than the base:
    TIGHTEN.  Largest absolute gap first; one gate, one change.
    """
    candidates = []
    for s in (stats.get("gate_rows") or []):
        if s.get("windows", 0) < min_windows:
            continue
        if s.get("burials", 0) < min_burials:
            continue
        gap = float(s.get("gap") or 0.0)
        if abs(gap) < gap_min:
            continue
        candidates.append(s)
    if candidates:
        candidates.sort(key=lambda s: (
            -abs(float(s["gap"])),
            0 if float(s["gap"]) > 0 else 1,
            -int(s["burials"]), s["gate"]))
        s = candidates[0]
        gap = float(s["gap"])
        action = "loosen" if gap > 0 else "tighten"
        spec = _change_spec(s["gate"], action)
        return {
            "week": stats.get("week"),
            "date": str(stats.get("generated_at") or "")[:10],
            "gate": s["gate"],
            "action": action,
            "direction": action,
            "change": spec["change"],
            "parameter": spec["parameter"],
            "factor": spec.get("factor"),
            "step_pts": spec.get("step_pts"),
            "bar_delta": spec.get("bar_delta"),
            "sample": {
                "windows": int(s["windows"]),
                "paid_windows": int(s["paid_windows"]),
                "burials": int(s["burials"]),
                "payers": int(s["payers"]),
            },
            "gate_share": round(float(s["payer_share"]), 6),
            "base_share": round(float(stats.get("base_share") or 0.0), 6),
            "gap": round(gap, 6),
            "window_share": round(float(s.get("window_share") or 0.0), 6),
            "base_window_share": round(
                float(stats.get("base_window_share") or 0.0), 6),
            "window_gap": round(float(s.get("window_gap") or 0.0), 6),
            "base_r": round(float(stats.get("base_r") or 0.0), 6),
            "low_windows": int(stats.get("low_windows") or 0),
            "trigger": "gate_share",
            "reason": (
                f"{s['gate']} refused a would-have-paid share of "
                f"{s['payer_share']:.1%} vs base {float(stats.get('base_share') or 0):.1%} "
                f"(gap {gap:+.1%}) over {s['windows']} windows / "
                f"{s['burials']} burials -> {action}"),
        }
    # The window payer ratio itself can call for a tightening when most
    # windows are clearly below base r for enough windows.
    n = int(stats.get("windows") or 0)
    low = int(stats.get("low_windows") or 0)
    if (n >= min_windows and low >= min_windows
            and low / n >= LOW_WINDOW_SHARE):
        gates = [g for g in (stats.get("gate_rows") or [])
                 if g.get("burials", 0) > 0]
        if gates:
            s = max(gates, key=lambda g: (g["burials"], g["gate"]))
            window_gap = float(stats.get("base_r") or 0.0) - float(
                stats.get("mean_window_r") or 0.0)
            action = "tighten"
            spec = _change_spec(s["gate"], action)
            return {
                "week": stats.get("week"),
                "date": str(stats.get("generated_at") or "")[:10],
                "gate": s["gate"], "action": action, "direction": action,
                "change": spec["change"],
                "parameter": spec["parameter"],
                "factor": spec.get("factor"),
                "step_pts": spec.get("step_pts"),
                "bar_delta": spec.get("bar_delta"),
                "sample": {
                    "windows": int(s["windows"]),
                    "paid_windows": int(s["paid_windows"]),
                    "burials": int(s["burials"]),
                    "payers": int(s["payers"]),
                },
                "gate_share": round(float(s["payer_share"]), 6),
                "base_share": round(float(stats.get("base_share") or 0.0), 6),
                "gap": round(float(s["gap"]), 6),
                "window_share": round(float(s.get("window_share") or 0.0), 6),
                "base_window_share": round(
                    float(stats.get("base_window_share") or 0.0), 6),
                "window_gap": round(float(s.get("window_gap") or 0.0), 6),
                "base_r": round(float(stats.get("base_r") or 0.0), 6),
                "low_windows": low,
                "trigger": "window_r",
                "reason": (
                    f"window payer ratio r is below base {float(stats.get('base_r') or 0):.1%} "
                    f"in {low}/{n} windows (gap {window_gap:+.1%}) -> tighten busiest gate {s['gate']}"),
            }
    return None


# ── 3. the ledger tape and the both-halves test ─────────────────────────
def _load_ledger_rows(gate, paths):
    first = {}
    for path in paths or ():
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict) or row.get("gate") != gate:
                    continue
                ts = _parse_ts(row.get("ts"))
                pair = row.get("pair")
                if ts is None or not pair:
                    continue
                rot = str(row.get("rot") or ts.strftime("%Y-%m-%d-%H-%M"))
                key = (str(pair), rot, gate)
                prev = first.get(key)
                if prev is None or ts < prev["_ts"]:
                    rec = dict(row)
                    rec["_ts"] = ts
                    first[key] = rec
    return sorted(first.values(), key=lambda r: r["_ts"])


def _load_ohlcv(cache_path):
    """Load the read-only OHLCV cache into per-pair sorted arrays."""
    path = Path(cache_path)
    if not path.exists():
        return {}
    uri = path.resolve().as_uri() + "?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
    except Exception:
        return {}
    out = {}
    try:
        cur = con.execute(
            "SELECT pair, ts, high, low, close FROM ohlcv "
            "WHERE pair IS NOT NULL ORDER BY pair, ts")
        for pair, ts, hi, lo, cl in cur:
            try:
                row = out.setdefault(str(pair), ([], [], [], []))
                row[0].append(int(ts))
                row[1].append(float(hi))
                row[2].append(float(lo))
                row[3].append(float(cl))
            except (TypeError, ValueError):
                continue
    except Exception:
        return {}
    finally:
        try:
            con.close()
        except Exception:
            pass
    return out


def _price_ledger_row(ohlcv, pair, ts: datetime):
    """Hindsight P&L in USD on the $1,000 model, read only from OHLCV."""
    arr = ohlcv.get(str(pair))
    if not arr:
        arr = ohlcv.get(str(pair).replace("/", ""))
    if not arr:
        return None
    ts_list, highs, lows, closes = arr
    ts_ms = int(ts.timestamp() * 1000)
    end_ms = ts_ms + HORIZON_H * 3_600_000
    i = bisect_left(ts_list, ts_ms)
    pre = closes[i - 1] if i > 0 else None
    if not pre or pre <= 0:
        return None
    goal_px = pre * (1.0 + GOAL_PCT / 100.0)
    stop_px = pre * (1.0 - STOP_PCT / 100.0)
    j = i
    move = None
    while j < len(ts_list) and ts_list[j] <= end_ms:
        hi = highs[j]
        lo = lows[j]
        if lo <= stop_px and hi >= goal_px:
            move = -STOP_PCT          # conservative when both hit in one bar
            break
        if hi >= goal_px:
            move = GOAL_PCT
            break
        if lo <= stop_px:
            move = -STOP_PCT
            break
        j += 1
    if move is None:
        if j <= i:
            return None
        move = (closes[j - 1] / pre - 1.0) * 100.0
    return STAKE_USD * (move - COST_PCT) / 100.0


def _climb_rules_read(rules_path):
    doc = _read_json(rules_path, {}) or {}
    out = dict(CLIMB_DEFAULTS)
    for k, v in doc.items():
        if k == "floor_cushion" and isinstance(v, dict):
            m = dict(CLIMB_DEFAULTS["floor_cushion"])
            m.update(v)
            out[k] = m
        elif k == "tide_mult" and isinstance(v, dict):
            m = dict(CLIMB_DEFAULTS["tide_mult"])
            m.update(v)
            out[k] = m
        elif k not in ("_note",):
            out[k] = v
    return out


def _strictness(console_state_path):
    doc = _read_json(console_state_path, {}) or {}
    v = _fv(doc.get("climb_strictness"))
    return v if v and v > 0 else CONSOL_STATE_DEFAULT_STRICTNESS


def _climb_decision(proposal, row, rules, strictness):
    """(current_pass, proposed_pass) for the climb gate's own failure."""
    gate = proposal["gate"]
    action = proposal["action"]
    factor = float(proposal.get("factor") or 1.0)
    climb = row.get("climb")
    detail = str(row.get("detail") or "")
    if not isinstance(climb, dict):
        return None
    if gate == "climb-floor":
        fl_dist = _fv(climb.get("climb_floor_dist_pct"))
        if fl_dist is None:
            return None
        direction = str(climb.get("climb_floor_dir") or "flat").lower()
        old_req = None
        m = re.search(r"cushion needs\s+([0-9.]+)\s*%", detail)
        if m:
            old_req = float(m.group(1))
        if old_req is None:
            cushion = float((rules.get("floor_cushion") or {}).get(
                direction, 1.0))
            old_req = GOAL_PCT * cushion * max(0.1, float(strictness or 1.0))
        new_req = old_req * factor
        floor_max = GOAL_PCT * float(rules.get("floor_max_goal_x") or 3.0)
        # The cliff cap still stands on the tightened side.
        new_req = min(new_req, floor_max - 0.1 * GOAL_PCT)
        cur = fl_dist >= old_req and fl_dist <= floor_max
        prop = fl_dist >= new_req and fl_dist <= floor_max
        return cur, prop
    if gate == "climb-clearance":
        room = _fv(climb.get("climb_room_pct"))
        old_req = _fv(climb.get("climb_required_pct"))
        m = re.search(r"required\s+([0-9.]+)\s*%", detail)
        if m:
            old_req = float(m.group(1))
        if room is None or old_req is None:
            return None
        new_req = old_req * factor
        return room >= old_req, room >= new_req
    if gate == "climb-er":
        er = _fv(climb.get("climb_er_pctile"))
        vol = _fv(climb.get("climb_vol_pctile"))
        if er is None:
            return None
        er_pts = er * 100.0 if er <= 1.0 else er
        bar = float(rules.get("er_chop_pctile") or 30.0)
        tide = str(row.get("tide") or "").strip().upper().split(" ")[0:1]
        tide = tide[0] if tide else "FLAT"
        if tide == "RISING":
            bar -= float(rules.get("er_tide_ease") or 10.0)
        elif tide == "OUT":
            bar += float(rules.get("er_tide_tighten") or 10.0)
        bar *= max(0.1, float(strictness or 1.0))
        squeezed = (vol is not None and vol >=
                    (1.0 - float(rules.get("squeeze_pctile") or 30.0) / 100.0))
        new_bar = bar * factor
        if squeezed:
            return True, True
        return er_pts >= bar, er_pts >= new_bar
    return None


def _gate_decision(proposal, row, rules, strictness):
    """(current_admitted, proposed_admitted) for one ledger row."""
    gate = proposal["gate"]
    action = proposal["action"]
    if gate in CLIMB_GATES and isinstance(row.get("climb"), dict):
        got = _climb_decision(proposal, row, rules, strictness)
        if got is not None:
            return got
    quick = _fv(row.get("quick"))
    floor = _fv(row.get("floor"))
    if quick is None or floor is None:
        return None
    delta = _fv(proposal.get("bar_delta"))
    if delta is None:
        delta = (-STEP_PCT_POINTS if action == "loosen"
                 else STEP_PCT_POINTS)
    bar = floor + delta          # loosen: bar moves down; tighten: up
    cur = quick >= floor
    prop = quick >= bar
    return cur, prop


def evaluate_on_tape(proposal, ledger_paths=None, ohlcv_path=None,
                     climb_rules_path=None, console_state_path=None):
    """Test the one proposed change on both halves of the ledger tape.

    The tape is the popup suppression ledger for this gate, deduped to first
    refusal per (pair, rotation, gate), priced on the read-only OHLCV cache
    with a +1.5% target / -0.75% stop / 7h horizon / 0.52% round-trip cost on
    a $1,000 stake.  It is split at the tape's timestamp midpoint.  Money must
    go UP on both halves against the current gate rule.
    """
    gate = proposal.get("gate")
    rows = _load_ledger_rows(gate, ledger_paths or LEDGER_PATHS)
    ohlcv = _load_ohlcv(ohlcv_path or OHLCV_PATH)
    rules = _climb_rules_read(climb_rules_path or CLIMB_RULES_PATH)
    strictness = _strictness(console_state_path or CONSOLE_STATE_PATH)
    if not rows:
        return {"passed": False, "reason": f"no ledger rows for {gate}",
                "tape": "popup_suppression_ledger+ohlcv_cache",
                "gate": gate, "rows": 0, "priced": 0, "halves": {}}
    priced = []
    for row in rows:
        net = _price_ledger_row(ohlcv, row.get("pair"), row["_ts"])
        if net is None:
            continue
        got = _gate_decision(proposal, row, rules, strictness)
        if got is None:
            continue
        cur, prop = got
        priced.append({"ts": row["_ts"].timestamp(), "net": float(net),
                       "current": bool(cur), "proposed": bool(prop),
                       "pair": row.get("pair")})
    if len(priced) < 2:
        return {"passed": False,
                "reason": "not enough priced ledger rows for two halves",
                "tape": "popup_suppression_ledger+ohlcv_cache",
                "gate": gate, "rows": len(rows), "priced": len(priced),
                "halves": {}}
    priced.sort(key=lambda r: r["ts"])
    lo_t, hi_t = priced[0]["ts"], priced[-1]["ts"]
    mid = (lo_t + hi_t) / 2.0
    h1 = [r for r in priced if r["ts"] <= mid]
    h2 = [r for r in priced if r["ts"] > mid]
    if not h1 or not h2:
        k = len(priced) // 2
        h1, h2 = priced[:k], priced[k:]
    halves = {}
    up_both = True
    for name, part in (("first", h1), ("second", h2)):
        base = sum(r["net"] for r in part if r["current"])
        new = sum(r["net"] for r in part if r["proposed"])
        added = sum(1 for r in part if r["proposed"] and not r["current"])
        removed = sum(1 for r in part if r["current"] and not r["proposed"])
        changed = sum(1 for r in part if r["current"] != r["proposed"])
        up = bool(new > base + 1e-9)
        if not up:
            up_both = False
        halves[name] = {
            "from": datetime.fromtimestamp(
                min(r["ts"] for r in part)).astimezone().isoformat(),
            "to": datetime.fromtimestamp(
                max(r["ts"] for r in part)).astimezone().isoformat(),
            "rows": len(part),
            "baseline_usd": round(base, 2),
            "proposed_usd": round(new, 2),
            "delta_usd": round(new - base, 2),
            "added": added, "removed": removed,
            "changed": changed,
            "money_up": up,
        }
    passed = bool(up_both and halves["first"]["changed"] > 0
                  and halves["second"]["changed"] > 0)
    if passed:
        reason = "money up on both halves"
    else:
        bad = [k for k in ("first", "second")
               if not halves[k]["money_up"]
               or halves[k]["changed"] <= 0]
        reason = ("both halves not up" if len(bad) == 2
                  else f"{bad[0]} half did not go up")
    return {
        "tape": "popup_suppression_ledger+ohlcv_cache",
        "gate": gate,
        "action": proposal.get("action"),
        "change": proposal.get("change"),
        "rows": len(rows), "priced": len(priced),
        "split_at": datetime.fromtimestamp(mid).astimezone().isoformat(),
        "model": {"stake_usd": STAKE_USD, "goal_pct": GOAL_PCT,
                  "stop_pct": STOP_PCT, "cost_pct": COST_PCT,
                  "horizon_h": HORIZON_H},
        "halves": halves,
        "baseline_total_usd": round(
            sum(h["baseline_usd"] for h in halves.values()), 2),
        "proposed_total_usd": round(
            sum(h["proposed_usd"] for h in halves.values()), 2),
        "both_halves_up": bool(up_both),
        "passed": passed,
        "reason": reason,
    }


# ── 4. one-line decision log and live-rule apply ────────────────────────
def format_decision_line(rec):
    """One line: date, gate, change, numbers, accepted or rejected."""
    sample = rec.get("sample") or {}
    test = rec.get("test") or {}
    halves = test.get("halves") or {}
    h1 = (halves.get("first") or {}).get("delta_usd")
    h2 = (halves.get("second") or {}).get("delta_usd")
    nums = (f"w={sample.get('windows', 0)} "
            f"paid_w={sample.get('paid_windows', 0)} "
            f"B={sample.get('burials', 0)} P={sample.get('payers', 0)} "
            f"share={float(rec.get('gate_share') or 0):.3f} "
            f"base={float(rec.get('base_share') or 0):.3f} "
            f"gap={float(rec.get('gap') or 0):+.3f}")
    extra = (f"h1={h1:+.2f} h2={h2:+.2f}" if isinstance(h1, (int, float))
             and isinstance(h2, (int, float)) else "h1=— h2=—")
    verdict = str(rec.get("decision") or "").upper()
    line = (f"{rec.get('date') or ''} | gate={rec.get('gate') or 'none'} | "
            f"change={rec.get('change') or 'none'} | {nums} | {extra} | "
            f"{verdict}")
    return " ".join(line.split())


def _append_decision(rec, decisions_path):
    line = rec.get("line") or format_decision_line(rec)
    rec["line"] = line
    path = Path(decisions_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
    return line


def _recent_decisions(decisions_path, limit=5):
    rows = _read_jsonl(decisions_path)
    out = []
    for r in rows[-max(0, int(limit)):]:
        r = dict(r)
        if not r.get("line"):
            r["line"] = format_decision_line(r)
        out.append(r)
    out.reverse()          # newest first for the console
    return out


def apply_live_change(proposal, rules_path=None, climb_rules_path=None,
                      test=None):
    """Write the accepted change.  Call ONLY after the both-halves pass."""
    now = datetime.now().astimezone().isoformat()
    path = Path(rules_path or RULES_PATH)
    doc = _read_json(path, {}) or {}
    rules = doc.get("rules") if isinstance(doc.get("rules"), dict) else {}
    rules[str(proposal["gate"])] = {
        "gate": proposal["gate"],
        "action": proposal.get("action"),
        "change": proposal.get("change"),
        "parameter": proposal.get("parameter"),
        "factor": proposal.get("factor"),
        "step_pts": proposal.get("step_pts"),
        "bar_delta": proposal.get("bar_delta"),
        "week": proposal.get("week"),
        "accepted_at": now,
        "test": {
            "both_halves_up": bool((test or {}).get("both_halves_up")),
            "halves": (test or {}).get("halves") or {},
        },
    }
    doc = {"version": 1, "updated_at": now, "rules": rules}
    _write_json_atomic(path, doc)
    applied = {"override_file": str(path)}
    gate = proposal.get("gate")
    if gate in CLIMB_GATES:
        cpath = Path(climb_rules_path or CLIMB_RULES_PATH)
        cur = _read_json(cpath, {}) or {}
        factor = float(proposal.get("factor") or 1.0)
        param = proposal.get("parameter")
        if param == "floor_cushion":
            old = dict(CLIMB_DEFAULTS["floor_cushion"])
            if isinstance(cur.get("floor_cushion"), dict):
                old.update(cur["floor_cushion"])
            new = {k: round(max(0.1, min(3.0, float(v) * factor)), 4)
                   for k, v in old.items()}
            cur["floor_cushion"] = new
        elif param == "tide_mult":
            old = dict(CLIMB_DEFAULTS["tide_mult"])
            if isinstance(cur.get("tide_mult"), dict):
                old.update(cur["tide_mult"])
            new = {k: round(max(0.5, min(8.0, float(v) * factor)), 4)
                   for k, v in old.items()}
            cur["tide_mult"] = new
        elif param == "er_chop_pctile":
            old = float(cur.get("er_chop_pctile",
                                CLIMB_DEFAULTS["er_chop_pctile"]))
            cur["er_chop_pctile"] = round(
                max(5.0, min(90.0, old * factor)), 4)
        _write_json_atomic(cpath, cur)
        applied["climb_rules"] = str(cpath)
    return applied


# ── 5. weekly orchestration + console reader ────────────────────────────
def run_weekly(now=None, force=False, telemetry_path=None,
               ledger_paths=None, ohlcv_path=None, state_path=None,
               decisions_path=None, rules_path=None,
               climb_rules_path=None, console_state_path=None,
               tape_eval=None):
    """Run the weekly loop once.  Without ``force``, a week runs once."""
    now = _now_aware(now)
    week = _iso_week(now)
    state_path = Path(state_path or STATE_PATH)
    decisions_path = Path(decisions_path or DECISIONS_PATH)
    with _LOCK:
        prev = _read_json(state_path, {}) or {}
        if not force and prev.get("last_run_week") == week:
            out = dict(prev)
            out["skipped"] = True
            return out
        events = _read_jsonl(telemetry_path or TELEMETRY_PATH)
        stats = compute_weekly_stats(events, now=now)
        proposal = choose_proposal(stats)
        applied = None
        if proposal:
            if tape_eval is not None:
                test = tape_eval(proposal)
            else:
                test = evaluate_on_tape(
                    proposal,
                    ledger_paths=ledger_paths,
                    ohlcv_path=ohlcv_path,
                    climb_rules_path=climb_rules_path,
                    console_state_path=console_state_path)
            passed = bool(isinstance(test, dict) and test.get("passed"))
            decision = "accepted" if passed else "rejected"
            rec = dict(proposal)
            rec["test"] = test
            rec["decision"] = decision
            rec["accepted"] = passed
            rec["reason"] = (test.get("reason") if isinstance(test, dict)
                             else "") or ("money up on both halves" if passed
                                          else "both-halves test failed")
            if passed:
                applied = apply_live_change(
                    proposal, rules_path=rules_path,
                    climb_rules_path=climb_rules_path, test=test)
            rec["applied"] = applied
            rec["line"] = format_decision_line(rec)
            _append_decision(rec, decisions_path)
            latest = rec
        else:
            rec = {
                "week": week,
                "date": now.date().isoformat(),
                "gate": None, "action": None, "change": None,
                "sample": {
                    "windows": int(stats.get("windows") or 0),
                    "paid_windows": int(stats.get("paid_windows") or 0),
                    "burials": int(stats.get("burials") or 0),
                    "payers": int(stats.get("payers") or 0),
                },
                "gate_share": None,
                "base_share": round(float(stats.get("base_share") or 0), 6),
                "gap": 0.0,
                "test": None,
                "decision": "no_proposal",
                "accepted": False,
                "reason": (f"no gate cleared {MIN_WINDOWS} windows / "
                           f"{MIN_BURIALS} burials and the {GAP_MIN:.0%} gap; "
                           f"window r low in {stats.get('low_windows', 0)}/"
                           f"{stats.get('windows', 0)} windows"),
                "applied": None,
            }
            rec["line"] = format_decision_line(rec)
            _append_decision(rec, decisions_path)
            latest = prev.get("latest_proposal")
        state = {
            "version": 1,
            "controller": "overwatch_gate_learning",
            "loop": "weekly gate learning — plates as feedback, not a buy filter",
            "last_run_week": week,
            "week": week,
            "run_at": now.isoformat(),
            "stats": {
                "week": stats.get("week"),
                "from": stats.get("from"), "to": stats.get("to"),
                "windows": stats.get("windows"),
                "paid_windows": stats.get("paid_windows"),
                "burials": stats.get("burials"),
                "payers": stats.get("payers"),
                "base_share": stats.get("base_share"),
                "base_r": stats.get("base_r"),
                "base_window_share": stats.get("base_window_share"),
                "mean_window_r": stats.get("mean_window_r"),
                "low_r_bar": stats.get("low_r_bar"),
                "low_windows": stats.get("low_windows"),
                "gates": stats.get("gates"),
            },
            "latest_proposal": latest,
            "last_decision": rec,
            "last_decisions": _recent_decisions(decisions_path, limit=5),
        }
        _write_json_atomic(state_path, state)
        state["skipped"] = False
        return state


def read_console_state(limit=5, state_path=None, decisions_path=None):
    """Fail-soft latest proposal + recent decisions for the console."""
    state = _read_json(state_path or STATE_PATH, {}) or {}
    decisions = _recent_decisions(decisions_path or DECISIONS_PATH,
                                  limit=limit)
    if not decisions:
        decisions = list(state.get("last_decisions") or [])[:limit]
    return {
        "week": state.get("last_run_week") or state.get("week"),
        "run_at": state.get("run_at"),
        "latest_proposal": state.get("latest_proposal"),
        "decisions": decisions,
    }


def _summary_for_stdout(state):
    rec = state.get("last_decision") or state.get("latest_proposal") or {}
    return {
        "week": state.get("week"),
        "decision": rec.get("decision"),
        "gate": rec.get("gate"),
        "action": rec.get("action"),
        "change": rec.get("change"),
        "line": rec.get("line"),
        "applied": rec.get("applied"),
    }


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Weekly Overwatch gate learning")
    ap.add_argument("--once", action="store_true",
                    help="run one weekly pass and print the decision")
    ap.add_argument("--force", action="store_true",
                    help="re-run even if this ISO week already ran")
    ap.add_argument("--now", default=None, help="ISO timestamp override")
    ap.add_argument("--status", action="store_true",
                    help="show the latest stored proposal and decisions")
    args = ap.parse_args(argv)
    if args.status:
        print(json.dumps(read_console_state(), indent=2, default=str))
        return 0
    state = run_weekly(now=args.now, force=bool(args.force or args.once))
    out = _summary_for_stdout(state)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
