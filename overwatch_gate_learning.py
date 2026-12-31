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
# Env overrides keep the twin / paper runners inside their own folder;
# unset = the live files, unchanged.
TELEMETRY_PATH = Path(os.environ.get("SCOUT_GATE_TELEMETRY")
                      or (ROOT / "artifacts" / "auto_adjust" / "telemetry.jsonl"))
_env_ledgers = os.environ.get("SCOUT_GATE_LEDGERS")
LEDGER_PATHS = (tuple(Path(x) for x in _env_ledgers.split(os.pathsep) if x)
                if _env_ledgers else (
                    ROOT / "popup_suppressions.jsonl",
                    ROOT / "popup_suppressions.archive.jsonl",
                ))
OHLCV_PATH = Path(os.environ.get("SCOUT_GATE_OHLCV")
                  or (ROOT / "ohlcv_cache.db"))
STATE_PATH = Path(os.environ.get("SCOUT_GATE_LEARNING_STATE")
                  or (ROOT / "overwatch_gate_learning.json"))
DECISIONS_PATH = Path(os.environ.get("SCOUT_GATE_DECISIONS")
                      or (ROOT / "overwatch_gate_decisions.jsonl"))
RULES_PATH = Path(os.environ.get("SCOUT_GATE_RULES")
                  or (ROOT / "overwatch_gate_rules.json"))
CLIMB_RULES_PATH = Path(os.environ.get("SCOUT_CLIMB_RULES")
                        or (ROOT / "climb_rules.json"))
CONSOLE_STATE_PATH = Path(os.environ.get("SCOUT_CONSOLE_STATE")
                          or (ROOT / "console_state.json"))

# ── the weekly bar (documented, one place) ─────────────────────────────
LOOKBACK_DAYS = 7
GAP_MIN = 0.05             # 5 percentage points away from the base rate
MIN_WINDOWS = 20           # enough windows before a gate can be called worse
MIN_BURIALS = 30           # per gate: B >= 30 (work order 2026-12-20)
LOW_WINDOW_SHARE = 0.50    # tighten trigger: most windows below base r - gap

# ── the causal test bar and dials (work order 2026-12-20) ──────────────
MIN_TRADES = 20            # at least 20 proposed trades on the tape
QUARTERS = 4               # split the tape into 4 chronological quarters
QUARTERS_NEEDED = 3        # at least 3 of 4 quarters must gain money
SHRINK_PRIOR_B = 20.0      # shrink small samples toward the pooled base rate
WILSON_Z = 1.96            # 95% lower/upper bound
EWMA_SPAN = 6              # window payer ratio: last 6 complete windows
EWMA_MIN_WINDOWS = 5       # require at least 5 complete windows
R_BAR = 0.25               # the machine's r = 0.25 tighten bar
ALPHA_MIN, ALPHA_MAX = 0.85, 1.15
ALPHA_MIN_SAMPLE = 30

# ── causal tuning inputs for the Overwatch auto-tune (2026-12-21) ────────
# Same closed-window rules as the weekly loop.  These values feed entry and
# size tuning in overwatch_optimizer only when the existing gate_quality_wired
# / payer_ratio_wired dials are ON.
TUNE_MIN_WINDOWS = MIN_WINDOWS
TUNE_MIN_BURIALS = MIN_BURIALS
TUNE_SIZE_FLOOR = 0.8
_TUNE_CACHE = {"key": None, "doc": None}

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
        import telemetry_guard as _telemetry_guard
        _telemetry_guard.ensure_if_live(path)
    except Exception:
        pass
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


def week_key(now=None) -> str:
    """ONE local ISO-week boundary for the trigger and gate learning.

    The Overwatch weekly trigger used UTC while gate learning used the local
    timezone.  At 00:04 UTC Monday the trigger marked UTC W52 done while
    local Sunday still belonged to W51, so gate learning skipped.  Both
    sides now call this function with the local ISO week.
    """
    if now is None:
        dt = datetime.now().astimezone()
    elif isinstance(now, datetime):
        dt = now.astimezone()
    else:
        parsed = _parse_ts(now)
        dt = parsed.astimezone() if parsed is not None else datetime.now().astimezone()
    cal = dt.isocalendar()
    return f"{cal[0]}-W{cal[1]:02d}"


def _iso_week(now: datetime) -> str:
    return week_key(now)


def wilson_interval(k, n, z=WILSON_Z):
    """Wilson 95% score interval (lower, upper) for k successes in n."""
    if n <= 0:
        return 0.0, 1.0
    p = max(0.0, min(1.0, float(k) / float(n)))
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def _dial_on(name):
    try:
        import plate_wiring
        return bool(plate_wiring.dial_on(name))
    except Exception:
        return False


# ── 1. weekly telemetry statistics (read only) ─────────────────────────
def rotation_windows(events, now=None, days=LOOKBACK_DAYS):
    """Deduped rotation windows in the trailing ``days`` READ ONLY.

    A rotation re-emits on every apply/queue/refuse re-evaluation.  Each
    rotation contributes its MAX-B snapshot once (ties: latest timestamp).
    Windows with zero burials are the hook's pad, not data.  Only windows
    whose 7-hour pricing window has CLOSED (ts + 7h <= now) count: a refusal
    counts only after its forward window has closed (work order 2026-12-20).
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
        if ts + timedelta(hours=HORIZON_H) > now:
            continue          # pricing window still open — no future data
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
        # conservative bounds + small-sample shrink toward the pooled rate
        lb, ub = wilson_interval(s["burials"] and s["payers"] or 0,
                                 s["burials"])
        s["payer_share_lb"] = round(lb, 6)
        s["payer_share_ub"] = round(ub, 6)
        s["payer_share_shrunk"] = round(
            (s["payers"] + SHRINK_PRIOR_B * base_share) /
            (s["burials"] + SHRINK_PRIOR_B), 6) if s["burials"] else 0.0
        s["gap_lb"] = round(lb - base_share, 6)
        s["gap_ub"] = round(base_share - ub, 6)
    # causal window payer ratio: EWMA over the last 6 COMPLETE windows
    ew_windows = windows[-EWMA_SPAN:]
    ewma = None
    ewma_n = 0
    ewma_upper = None
    if len(ew_windows) >= EWMA_MIN_WINDOWS:
        a = 2.0 / (EWMA_SPAN + 1.0)
        ewma = ew_windows[0]["r"]
        for w in ew_windows[1:]:
            ewma = a * w["r"] + (1.0 - a) * ewma
        ewma_n = sum(w["burials"] for w in ew_windows)
        _, ewma_upper = wilson_interval(ewma * ewma_n, ewma_n)
    low_persist = bool(ewma_upper is not None and ewma_upper < R_BAR)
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
        "ewma_windows": len(ew_windows),
        "ewma_r": round(ewma, 6) if ewma is not None else None,
        "ewma_n": ewma_n,
        "ewma_upper": round(ewma_upper, 6) if ewma_upper is not None else None,
        "low_persist": low_persist,
        "closed_only": True,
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


def _proposal_base(stats, s):
    return {
        "week": stats.get("week"),
        "date": str(stats.get("generated_at") or "")[:10],
        "gate": s["gate"],
        "sample": {
            "windows": int(s["windows"]),
            "paid_windows": int(s["paid_windows"]),
            "burials": int(s["burials"]),
            "payers": int(s["payers"]),
        },
        "gate_share": round(float(s["payer_share"]), 6),
        "base_share": round(float(stats.get("base_share") or 0.0), 6),
        "gap": round(float(s.get("gap") or 0.0), 6),
        "window_share": round(float(s.get("window_share") or 0.0), 6),
        "base_window_share": round(
            float(stats.get("base_window_share") or 0.0), 6),
        "window_gap": round(float(s.get("window_gap") or 0.0), 6),
        "base_r": round(float(stats.get("base_r") or 0.0), 6),
        "low_windows": int(stats.get("low_windows") or 0),
    }


def choose_proposal(stats, min_windows=MIN_WINDOWS,
                    min_burials=MIN_BURIALS, gap_min=GAP_MIN,
                    allow_window_r=False):
    """Pick the ONE gate change this week, or None.

    The test bar (work order 2026-12-20): a gate needs at least
    ``min_burials`` (B >= 30) and its Wilson 95% bound must clear the base
    rate by ``gap_min``.  Lower bound above base -> LOOSEN.  Upper bound
    below base -> TIGHTEN.  Small samples shrink toward the pooled rate in
    the reported share.  Largest bound gap first; one gate, one change.

    The window payer ratio trigger uses the CAUSAL EWMA over the last 6
    complete windows (at least 5), only when its upper bound is below the
    0.25 bar and the payer_ratio_wired dial is ON.
    """
    base = float(stats.get("base_share") or 0.0)
    candidates = []
    for s in (stats.get("gate_rows") or []):
        if s.get("windows", 0) < min_windows:
            continue
        if s.get("burials", 0) < max(min_burials, 30):
            continue
        share = float(s.get("payer_share") or 0.0)
        lb = _fv(s.get("payer_share_lb"))
        ub = _fv(s.get("payer_share_ub"))
        if lb is None or ub is None:
            lb, ub = wilson_interval(s.get("payers", 0), s.get("burials", 0))
        if lb - base >= gap_min:
            candidates.append((s, "loosen", lb - base))
        elif base - ub >= gap_min:
            candidates.append((s, "tighten", base - ub))
    if candidates:
        candidates.sort(key=lambda c: (
            -c[2], 0 if c[1] == "loosen" else 1,
            -int(c[0]["burials"]), c[0]["gate"]))
        s, action, bound_gap = candidates[0]
        spec = _change_spec(s["gate"], action)
        out = _proposal_base(stats, s)
        out.update({
            "action": action, "direction": action,
            "change": spec["change"],
            "parameter": spec["parameter"],
            "factor": spec.get("factor"),
            "step_pts": spec.get("step_pts"),
            "bar_delta": spec.get("bar_delta"),
            "payer_share_lb": round(float(s.get("payer_share_lb") or 0.0), 6),
            "payer_share_ub": round(float(s.get("payer_share_ub") or 0.0), 6),
            "payer_share_shrunk": s.get("payer_share_shrunk"),
            "gap_bound": round(bound_gap, 6),
            "trigger": "gate_share",
            "reason": (
                f"{s['gate']} refused a would-have-paid share of "
                f"{s['payer_share']:.1%} vs base {base:.1%} "
                f"(Wilson bound gap {bound_gap:+.1%}) over {s['windows']} "
                f"windows / {s['burials']} burials -> {action}"),
        })
        return out
    if not allow_window_r:
        return None
    ew_windows = int(stats.get("ewma_windows") or 0)
    ewma_upper = _fv(stats.get("ewma_upper"))
    if (ew_windows >= EWMA_MIN_WINDOWS and ewma_upper is not None
            and ewma_upper < R_BAR):
        gates = [g for g in (stats.get("gate_rows") or [])
                 if g.get("burials", 0) > 0]
        if gates:
            s = max(gates, key=lambda g: (g["burials"], g["gate"]))
            action = "tighten"
            spec = _change_spec(s["gate"], action)
            mult = round(max(0.8, min(1.0, 1.0 - (R_BAR - ewma_upper))), 4)
            out = _proposal_base(stats, s)
            out.update({
                "action": action, "direction": action,
                "change": spec["change"],
                "parameter": spec["parameter"],
                "factor": spec.get("factor"),
                "step_pts": spec.get("step_pts"),
                "bar_delta": spec.get("bar_delta"),
                "trigger": "window_r",
                "ewma_windows": ew_windows,
                "ewma_r": stats.get("ewma_r"),
                "ewma_upper": round(ewma_upper, 6),
                "size_multiplier": mult,
                "reason": (
                    f"causal window payer EWMA r={float(stats.get('ewma_r') or 0):.1%} "
                    f"upper bound {ewma_upper:.1%} below {R_BAR:.0%} over "
                    f"{ew_windows} complete windows -> tighten busiest gate "
                    f"{s['gate']}"),
            })
            return out
    return None


def causal_tuning_inputs(now=None, events=None, telemetry_path=None):
    """Causal gate-quality, window payer-ratio and capture-ratio inputs.

    Uses only closed 7-hour windows, read-only.  Gate quality is the pooled
    would-be-payer share of refusals over the trailing week; it is poor when
    that share is at least GAP_MIN above the R_BAR (0.25) bar.  The window
    payer ratio is the causal EWMA over the last 6 complete windows (need 5+)
    and is low when its Wilson upper bound is below R_BAR.  capture_ratio is
    the Learning plate's median-payer capture (same rows and fill math the
    plate shows), so the number on screen is the input the tuner receives.
    Fail-open: a missing or small sample is reported as unavailable and
    changes nothing.
    """
    now = _now_aware(now)
    key = None
    if events is None:
        path = Path(telemetry_path or TELEMETRY_PATH)
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = None
        key = (str(path), mtime, int(now.timestamp() // 30))
        with _LOCK:
            if (_TUNE_CACHE.get("key") == key
                    and _TUNE_CACHE.get("doc") is not None):
                return dict(_TUNE_CACHE["doc"])
        events = _read_jsonl(path)
    stats = compute_weekly_stats(events, now=now)
    n_windows = int(stats.get("windows") or 0)
    burials = int(stats.get("burials") or 0)
    payers = int(stats.get("payers") or 0)
    share = _fv(stats.get("base_share"))
    gq_ok = (n_windows >= TUNE_MIN_WINDOWS and burials >= TUNE_MIN_BURIALS
             and share is not None)
    gate_quality = {
        "available": bool(gq_ok),
        "share": round(share, 6) if share is not None else None,
        "bar": R_BAR,
        "windows": n_windows,
        "burials": burials,
        "payers": payers,
        "poor": bool(gq_ok and (share - R_BAR) >= GAP_MIN),
        "reason": ("" if gq_ok else
                   f"need {TUNE_MIN_WINDOWS} closed windows / "
                   f"{TUNE_MIN_BURIALS} burials"),
    }
    ew_windows = int(stats.get("ewma_windows") or 0)
    ewma_r = _fv(stats.get("ewma_r"))
    ewma_upper = _fv(stats.get("ewma_upper"))
    low = bool(ew_windows >= EWMA_MIN_WINDOWS and ewma_upper is not None
               and ewma_upper < R_BAR)
    size_mult = 1.0
    if low:
        size_mult = max(TUNE_SIZE_FLOOR,
                        min(1.0, 1.0 - (R_BAR - float(ewma_upper))))
    payer_ratio = {
        "available": bool(ew_windows >= EWMA_MIN_WINDOWS
                          and ewma_upper is not None),
        "ewma_windows": ew_windows,
        "ewma_r": round(ewma_r, 6) if ewma_r is not None else None,
        "ewma_upper": round(ewma_upper, 6) if ewma_upper is not None else None,
        "bar": R_BAR,
        "low_persist": low,
        "size_multiplier": round(size_mult, 4),
    }
    try:
        capture = plate_capture_ratio(now=now)
    except Exception:
        capture = {"available": False, "capture_ratio": 1.0,
                   "n_payers": 0, "source": "learning_plate"}
    doc = {
        "causal": True,
        "closed_window_h": HORIZON_H,
        "as_of": now.isoformat(),
        "gate_quality": gate_quality,
        "payer_ratio": payer_ratio,
        "capture_ratio": capture,
    }
    if key is not None:
        with _LOCK:
            _TUNE_CACHE.update({"key": key, "doc": doc})
    return doc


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
    def _slice(part):
        base = sum(r["net"] for r in part if r["current"])
        new = sum(r["net"] for r in part if r["proposed"])
        added = sum(1 for r in part if r["proposed"] and not r["current"])
        removed = sum(1 for r in part if r["current"] and not r["proposed"])
        changed = sum(1 for r in part if r["current"] != r["proposed"])
        return {
            "from": datetime.fromtimestamp(
                min(r["ts"] for r in part)).astimezone().isoformat(),
            "to": datetime.fromtimestamp(
                max(r["ts"] for r in part)).astimezone().isoformat(),
            "rows": len(part),
            "trades": sum(1 for r in part if r["proposed"]),
            "baseline_usd": round(base, 2),
            "proposed_usd": round(new, 2),
            "delta_usd": round(new - base, 2),
            "added": added, "removed": removed,
            "changed": changed,
            "money_up": bool(new > base + 1e-9),
        }

    halves = {}
    up_both = True
    for name, part in (("first", h1), ("second", h2)):
        h = _slice(part)
        if not h["money_up"]:
            up_both = False
        halves[name] = h
    # 4 chronological quarters (equal-count time slices) — at least 3 of 4
    # must gain money.  Fresh means forward-only closed-window data only.
    quarters = []
    n_priced = len(priced)
    for qi in range(QUARTERS):
        a_i = (n_priced * qi) // QUARTERS
        b_i = (n_priced * (qi + 1)) // QUARTERS
        part = priced[a_i:b_i]
        if not part:
            continue
        q = _slice(part)
        q["quarter"] = qi + 1
        quarters.append(q)
    quarters_passed = sum(1 for q in quarters
                          if q["money_up"] and q["changed"] > 0)
    trades = sum(1 for r in priced if r["proposed"])
    passed = bool(up_both and halves["first"]["changed"] > 0
                  and halves["second"]["changed"] > 0
                  and trades >= MIN_TRADES
                  and len(quarters) == QUARTERS
                  and quarters_passed >= QUARTERS_NEEDED)
    if passed:
        reason = ("money up on both halves, at least 3 of 4 quarters and "
                  f"{MIN_TRADES}+ trades")
    else:
        bad = [k for k in ("first", "second")
               if not halves[k]["money_up"]
               or halves[k]["changed"] <= 0]
        if bad:
            reason = ("both halves not up" if len(bad) == 2
                      else f"{bad[0]} half did not go up")
        elif trades < MIN_TRADES:
            reason = f"only {trades} trades (need {MIN_TRADES})"
        else:
            reason = (f"only {quarters_passed} of {QUARTERS} quarters up "
                      f"(need {QUARTERS_NEEDED})")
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
        "quarters": quarters,
        "quarters_passed": quarters_passed,
        "trades": trades,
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


# ── 4b. burial hindsight -> causal alpha multiplier (item 3) ────────────
def _all_ledger_rows(paths):
    """First refusal per (pair, rotation, gate) across every gate."""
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
                if not isinstance(row, dict):
                    continue
                gate = str(row.get("gate") or "")
                ts = _parse_ts(row.get("ts"))
                pair = row.get("pair")
                if not gate or ts is None or not pair:
                    continue
                rot = str(row.get("rot") or ts.strftime("%Y-%m-%d-%H-%M"))
                key = (str(pair), rot, gate)
                prev = first.get(key)
                if prev is None or ts < prev["_ts"]:
                    rec = dict(row)
                    rec["_ts"] = ts
                    first[key] = rec
    return sorted(first.values(), key=lambda r: r["_ts"])


def causal_burial_alpha(ledger_paths=None, ohlcv_path=None, now=None,
                        min_sample=ALPHA_MIN_SAMPLE):
    """Causal alpha multiplier from COMPLETED 7h refusal windows only.

    Per gate: use only refusals whose 7-hour pricing window has closed
    (ts + 7h <= now).  Payer = net capture after spread and fee is positive.
    The raw multiplier is 1 + (payer_rate - 0.25), shrunk toward 1.0 for
    small samples by n/(n+30) (and held at 1.0 below 30 samples), then
    clamped to 0.85-1.15.  No max-high data is used.
    """
    now = _now_aware(now)
    rows = _all_ledger_rows(ledger_paths or LEDGER_PATHS)
    ohlcv = _load_ohlcv(ohlcv_path or OHLCV_PATH)
    groups = {}
    for row in rows:
        ts = row["_ts"]
        if ts.timestamp() + HORIZON_H * 3600.0 > now.timestamp():
            continue          # forward window still open — not causal yet
        net = _price_ledger_row(ohlcv, row.get("pair"), ts)
        if net is None:
            continue
        gate = str(row.get("gate") or "?")
        g = groups.setdefault(gate, {"n": 0, "payers": 0,
                                     "captures": [], "net_usd": 0.0})
        g["n"] += 1
        g["captures"].append(net / STAKE_USD * 100.0)
        g["net_usd"] += net
        if net > 0:
            g["payers"] += 1
    out_gates = {}
    weighted = 0.0
    weight = 0
    for gate, g in sorted(groups.items()):
        n = g["n"]
        if n <= 0:
            continue
        rate = g["payers"] / n
        caps = sorted(g["captures"])
        med = caps[len(caps) // 2] if caps else 0.0
        if n >= min_sample:
            raw = 1.0 + (rate - R_BAR)
            shrink = n / (n + float(min_sample))
            mult = max(ALPHA_MIN, min(ALPHA_MAX,
                                      1.0 + (raw - 1.0) * shrink))
            weighted += mult * n
            weight += n
        else:
            mult = 1.0
        out_gates[gate] = {
            "n": n, "payers": g["payers"],
            "payer_rate": round(rate, 4),
            "median_capture_pct": round(med, 4),
            "net_usd": round(g["net_usd"], 2),
            "multiplier": round(mult, 4),
            "sample_ok": bool(n >= min_sample),
        }
    mult = round(weighted / weight, 4) if weight else 1.0
    mult = max(ALPHA_MIN, min(ALPHA_MAX, mult))
    return {
        "multiplier": mult,
        "gates": out_gates,
        "sample": sum(g["n"] for g in out_gates.values()),
        "min_sample": int(min_sample),
        "causal": True,
        "closed_window_h": HORIZON_H,
        "as_of": now.isoformat(),
    }


def burial_alpha_multiplier(now=None, ledger_paths=None, ohlcv_path=None):
    """Live alpha multiplier: 1.0 unless burial_alpha_wired is ON."""
    if not _dial_on("burial_alpha_wired"):
        return 1.0
    try:
        doc = causal_burial_alpha(ledger_paths=ledger_paths,
                                  ohlcv_path=ohlcv_path, now=now)
        return float(doc.get("multiplier") or 1.0)
    except Exception:
        return 1.0


def causal_capture_ratio(now=None, ledger_paths=None, ohlcv_path=None,
                         min_payers=30):
    """Median payer capture from CLOSED refusal windows (Learning plate).

    Mirrors the console fill model: half spread each side, round-trip fee,
    capture = max(fill, 0) / peak for payers whose 7h peak run >= 1.5%.
    Only refusals whose 7-hour window has closed are used.  When fewer
    than `min_payers` payer windows exist, returns unavailable -> 1.0.
    """
    now = _now_aware(now)
    rows = _all_ledger_rows(ledger_paths or LEDGER_PATHS)
    ohlcv = _load_ohlcv(ohlcv_path or OHLCV_PATH)
    first = {}
    for row in rows:
        key = (str(row.get("pair")),
               str(row.get("rot") or row["_ts"].strftime("%Y-%m-%d-%H-%M")))
        if key not in first:
            first[key] = row
    caps = []
    for row in first.values():
        ts = row["_ts"]
        if ts.timestamp() + HORIZON_H * 3600.0 > now.timestamp():
            continue
        pair = str(row.get("pair"))
        arr = ohlcv.get(pair) or ohlcv.get(pair.replace("/", ""))
        if not arr:
            continue
        ts_list, highs, _lows, closes = arr
        ts_ms = int(ts.timestamp() * 1000)
        end_ms = ts_ms + HORIZON_H * 3_600_000
        i = bisect_left(ts_list, ts_ms)
        if i <= 0:
            continue
        pre = closes[i - 1]
        if not pre or pre <= 0:
            continue
        hi = None
        j = i
        while j < len(ts_list) and ts_list[j] <= end_ms:
            h = highs[j]
            if hi is None or h > hi:
                hi = h
            j += 1
        if hi is None:
            continue
        peak = (hi / pre - 1.0) * 100.0
        if peak < 1.5:
            continue
        fill_entry = pre * (1.0 + 0.001 * 0.5)
        fill_exit = hi * (1.0 - 0.001 * 0.5)
        fill = (fill_exit / fill_entry - 1.0) * 100.0 - 0.26
        caps.append(max(fill, 0.0) / peak)
    n = len(caps)
    if n < int(min_payers):
        return {"available": False, "capture_ratio": 1.0,
                "n_payers": n, "min_payers": int(min_payers),
                "causal": True, "closed_window_h": HORIZON_H,
                "as_of": now.isoformat()}
    caps.sort()
    med = caps[(n - 1) // 2]      # lower-middle, conservative
    return {"available": True, "capture_ratio": round(med, 4),
            "n_payers": n, "min_payers": int(min_payers),
            "causal": True, "closed_window_h": HORIZON_H,
            "as_of": now.isoformat()}


def plate_capture_ratio(now=None, ledger_paths=None, ohlcv_path=None,
                        limit=400):
    """The Learning plate's median-payer capture, read-only.

    Mirrors app._burial_hindsight's fill_model exactly: the last `limit`
    suppression rows, first refusal per (pair, rot), spread and round-trip
    fee priced in, payers only (peak >= 1.5%), and the lower-middle payer
    chosen by capture.  The plate shows this value and the gate-learning
    input / alpha fill scaling receive the same number.
    """
    now = _now_aware(now)
    paths = ledger_paths or (ROOT / "popup_suppressions.jsonl",)
    rows = []
    for path in paths:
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
                        rows.append(row)
        except OSError:
            continue
    rows = [r for r in rows if r.get("pair")][-int(limit):]
    first = {}
    for row in rows:
        first.setdefault((str(row.get("pair")),
                          str(row.get("rot") or "day")), row)
    ohlcv = _load_ohlcv(ohlcv_path or OHLCV_PATH)
    stats = []
    for row in first.values():
        ts = _parse_ts(row.get("ts"))
        if ts is None:
            continue
        pair = str(row.get("pair"))
        arr = ohlcv.get(pair) or ohlcv.get(pair.replace("/", ""))
        if not arr:
            continue
        ts_list, highs, _lows, closes = arr
        ts_ms = int(ts.timestamp() * 1000)
        end_ms = ts_ms + HORIZON_H * 3_600_000
        i = bisect_left(ts_list, ts_ms)
        if i <= 0 or not closes[i - 1] or closes[i - 1] <= 0:
            continue
        pre = closes[i - 1]
        hi = None
        j = i
        while j < len(ts_list) and ts_list[j] <= end_ms:
            h = highs[j]
            if hi is None or h > hi:
                hi = h
            j += 1
        if hi is None:
            continue
        peak = (hi / pre - 1.0) * 100.0
        fill_entry = pre * (1.0 + 0.001 * 0.5)
        fill_exit = hi * (1.0 - 0.001 * 0.5)
        fill = (fill_exit / fill_entry - 1.0) * 100.0 - 0.26
        stats.append({"run": peak, "fill": max(fill, 0.0),
                      "capture": (round(max(fill, 0.0) / peak, 2)
                                  if peak > 0 else 0.0)})
    pays = sorted((s for s in stats if s["run"] >= GOAL_PCT),
                  key=lambda s: s["capture"])
    rep = pays[(len(pays) - 1) // 2] if pays else None
    if rep is None:
        return {"available": False, "capture_ratio": 1.0,
                "n_payers": 0, "median_capture": 0.0,
                "median_run": 0.0, "median_fill_run": 0.0,
                "as_of": now.isoformat(), "source": "learning_plate"}
    return {"available": True,
            "capture_ratio": round(float(rep["capture"]), 2),
            "n_payers": len(pays),
            "median_capture": round(float(rep["capture"]), 2),
            "median_run": round(float(rep["run"]), 2),
            "median_fill_run": round(float(rep["fill"]), 2),
            "as_of": now.isoformat(), "source": "learning_plate"}


def live_capture_ratio(now=None, ledger_paths=None, ohlcv_path=None):
    """Live capture ratio: 1.0 unless capture_ratio_wired is ON.

    Uses the Learning plate's shown median-payer capture so the number
    on screen is the ratio that scales the auto-adjust tuner.
    """
    if not _dial_on("capture_ratio_wired"):
        return 1.0
    try:
        doc = plate_capture_ratio(now=now, ledger_paths=ledger_paths,
                                  ohlcv_path=ohlcv_path)
        if not doc.get("available"):
            return 1.0
        return max(0.10, min(1.0, float(doc.get("capture_ratio") or 1.0)))
    except Exception:
        return 1.0


# ── 5. weekly orchestration + console reader ────────────────────────────
def run_weekly(now=None, force=False, telemetry_path=None,
               ledger_paths=None, ohlcv_path=None, state_path=None,
               decisions_path=None, rules_path=None,
               climb_rules_path=None, console_state_path=None,
               tape_eval=None, dial_check=None):
    """Run the weekly loop once.  Without ``force``, a week runs once."""
    now = _now_aware(now)
    week = _iso_week(now)
    dial_check = dial_check or _dial_on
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
        proposal = choose_proposal(
            stats,
            allow_window_r=bool(dial_check("payer_ratio_wired")))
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
                dial_name = ("payer_ratio_wired"
                             if proposal.get("trigger") == "window_r"
                             else "gate_quality_wired")
                if dial_check(dial_name):
                    applied = apply_live_change(
                        proposal, rules_path=rules_path,
                        climb_rules_path=climb_rules_path, test=test)
                else:
                    rec["reason"] = (str(rec.get("reason") or "test passed")
                                     + f"; live write held: {dial_name} "
                                       f"dial is OFF")
                    rec["dial_off"] = dial_name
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
                "ewma_windows": stats.get("ewma_windows"),
                "ewma_r": stats.get("ewma_r"),
                "ewma_n": stats.get("ewma_n"),
                "ewma_upper": stats.get("ewma_upper"),
                "low_persist": stats.get("low_persist"),
                "closed_only": stats.get("closed_only"),
                "gates": stats.get("gates"),
            },
            "dials": {
                "gate_quality_wired": bool(dial_check("gate_quality_wired")),
                "payer_ratio_wired": bool(dial_check("payer_ratio_wired")),
                "burial_alpha_wired": bool(dial_check("burial_alpha_wired")),
                "stalled_exit_wired": bool(dial_check("stalled_exit_wired")),
                "tide_state_wired": bool(dial_check("tide_state_wired")),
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
