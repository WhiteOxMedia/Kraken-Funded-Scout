"""Tests for the 2026-12-21 auto-tune wiring (Rainforest).

Proves:
  - timing tally is already read by Scout via timing_feedback (entry + exit)
  - gate quality and payer ratio produce causal closed-window inputs
  - the Overwatch auto-tune entry/size output changes when those values
    change, only when the existing dials are ON
  - dials OFF keep the old output (reversible, no restart)

Run with the Scout venv python from the scout folder:
    .venv/Scripts/python.exe test_auto_tune_wiring.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import overwatch_gate_learning as gl
import overwatch_optimizer as ow

PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone(timedelta(hours=-7)))


def ev(rid, ts, gate, b, p):
    return {
        "event": "auto_adjust",
        "rotation_id": rid,
        "timestamp": ts.isoformat(),
        "B": b,
        "P": p,
        "per_gate": [{"gate": gate, "B_g": b, "P_g": p}],
    }


def make_windows(b, p, n=21):
    """Closed 7h windows across the trailing week."""
    out = []
    for i in range(n):
        ts = NOW - timedelta(hours=8 + 4 * (n - i))
        out.append(ev(f"r{i}", ts, "climb-floor", b, p))
    return out


# ── 1. causal inputs: closed windows only, values move with the data ──────
poor_events = make_windows(4, 2)      # share 0.50 -> gate quality poor
good_events = make_windows(8, 1)      # share 0.125 -> gate quality good
low_pay_events = make_windows(20, 2)  # r 0.10 -> low payer EWMA
high_pay_events = make_windows(20, 10)  # r 0.50 -> not low

poor = gl.causal_tuning_inputs(now=NOW, events=poor_events)
good = gl.causal_tuning_inputs(now=NOW, events=good_events)
low_pay = gl.causal_tuning_inputs(now=NOW, events=low_pay_events)
high_pay = gl.causal_tuning_inputs(now=NOW, events=high_pay_events)

check("gate quality input uses completed windows and marks 50% share poor",
      poor["gate_quality"]["available"] and poor["gate_quality"]["poor"]
      and abs(poor["gate_quality"]["share"] - 0.5) < 1e-6,
      poor["gate_quality"])
check("gate quality input is not poor at 12.5% share",
      good["gate_quality"]["available"]
      and not good["gate_quality"]["poor"]
      and abs(good["gate_quality"]["share"] - 0.125) < 1e-6,
      good["gate_quality"])
check("payer ratio input: low EWMA upper < 0.25 and size in 0.8-1.0",
      low_pay["payer_ratio"]["available"]
      and low_pay["payer_ratio"]["low_persist"]
      and low_pay["payer_ratio"]["ewma_upper"] < 0.25
      and 0.8 <= low_pay["payer_ratio"]["size_multiplier"] <= 1.0,
      low_pay["payer_ratio"])
check("payer ratio input: high EWMA is not a trigger and size stays 1.0",
      high_pay["payer_ratio"]["available"]
      and not high_pay["payer_ratio"]["low_persist"]
      and high_pay["payer_ratio"]["size_multiplier"] == 1.0,
      high_pay["payer_ratio"])
# An open (not yet closed) 7h window cannot count.
open_only = [ev("open", NOW - timedelta(hours=2), "climb-floor", 20, 20)]
open_doc = gl.causal_tuning_inputs(now=NOW, events=open_only)
check("open 7h window is dropped: no causal sample",
      not open_doc["gate_quality"]["available"]
      and open_doc["gate_quality"]["windows"] == 0,
      open_doc["gate_quality"])

# ── 2. pure tuner decision changes with the value, only when dial ON ──────
OFF = {"gate_quality_wired": False, "payer_ratio_wired": False}
GQ_ON = {"gate_quality_wired": True, "payer_ratio_wired": False}
PR_ON = {"gate_quality_wired": False, "payer_ratio_wired": True}

off_poor = ow.apply_gate_learning_tune(0.0, 1.0, poor, OFF)
off_low = ow.apply_gate_learning_tune(0.0, 1.0, low_pay, OFF)
check("dials OFF: tuner output unchanged for any input",
      off_poor["confidence_bias_points"] == 0.0
      and off_poor["size_mult"] == 1.0
      and off_low["confidence_bias_points"] == 0.0
      and off_low["size_mult"] == 1.0,
      (off_poor, off_low))

gq_poor_on = ow.apply_gate_learning_tune(0.0, 1.0, poor, GQ_ON)
gq_good_on = ow.apply_gate_learning_tune(0.0, 1.0, good, GQ_ON)
check("gate_quality_wired ON: poor value changes entry (-0.5 pt) and size (0.9x)",
      gq_poor_on["confidence_bias_points"] == -0.5
      and gq_poor_on["size_mult"] == 0.9,
      gq_poor_on)
check("gate_quality_wired ON: good value leaves entry and size at base",
      gq_good_on["confidence_bias_points"] == 0.0
      and gq_good_on["size_mult"] == 1.0,
      gq_good_on)

pr_low_on = ow.apply_gate_learning_tune(0.0, 1.0, low_pay, PR_ON)
pr_high_on = ow.apply_gate_learning_tune(0.0, 1.0, high_pay, PR_ON)
check("payer_ratio_wired ON: low value changes entry (+0.5 pt) and size down (0.8-1.0)",
      pr_low_on["confidence_bias_points"] == 0.5
      and 0.8 <= pr_low_on["size_mult"] <= 1.0
      and pr_low_on["size_mult"] < 1.0,
      pr_low_on)
check("payer_ratio_wired ON: high value leaves entry and size at base",
      pr_high_on["confidence_bias_points"] == 0.0
      and pr_high_on["size_mult"] == 1.0,
      pr_high_on)

both = ow.apply_gate_learning_tune(0.0, 1.0, poor, {
    "gate_quality_wired": True, "payer_ratio_wired": True})
both_inputs = {"gate_quality": poor["gate_quality"],
               "payer_ratio": low_pay["payer_ratio"]}
both_signals = ow.apply_gate_learning_tune(0.0, 1.0, both_inputs, {
    "gate_quality_wired": True, "payer_ratio_wired": True})
check("both dials ON: both signals feed entry and size, size never rises",
      both["confidence_bias_points"] == -0.5
      and both["size_mult"] == 0.9
      and both_signals["confidence_bias_points"] == 0.0
      and both_signals["size_mult"] < both["size_mult"]
      and 0.5 <= both_signals["size_mult"] < 1.0,
      (both, both_signals))
check("tuner clamps entry bias to the existing rail",
      ow.apply_gate_learning_tune(5.0, 1.0, low_pay, PR_ON)[
          "confidence_bias_points"] == 5.0
      and ow.apply_gate_learning_tune(-5.0, 1.0, poor, GQ_ON)[
          "confidence_bias_points"] == -5.0)

# ── 3. live readers (confidence_bias_points / size_multiplier) ────────────
with tempfile.TemporaryDirectory() as td:
    state_p = Path(td) / "overwatch_state.json"
    state_p.write_text(json.dumps({
        "schema": 1, "confidence_bias_points": 0.0,
        "goal_bias_pct": 0.0, "size_mult": 1.0,
    }), encoding="utf-8")
    old_state = ow.STATE_FILE
    old_inputs = ow._live_tuning_inputs
    for k in ("GATE_QUALITY_WIRED", "PAYER_RATIO_WIRED"):
        os.environ.pop(k, None)
    ow.STATE_FILE = state_p
    try:
        # Live dial FILES are ON now, so force the non-tested dial OFF by env.
        os.environ["GATE_QUALITY_WIRED"] = "0"
        ow._live_tuning_inputs = lambda: low_pay
        os.environ["PAYER_RATIO_WIRED"] = "1"
        on_conf = ow.confidence_bias_points()
        on_size = ow.size_multiplier()
        ow._live_tuning_inputs = lambda: high_pay
        off_value_conf = ow.confidence_bias_points()
        off_value_size = ow.size_multiplier()
        check("live reader: dial ON changes output when value is low",
              on_conf == 0.5 and 0.8 <= on_size < 1.0,
              (on_conf, on_size))
        check("live reader: same dial ON with high value restores base",
              off_value_conf == 0.0 and off_value_size == 1.0,
              (off_value_conf, off_value_size))
        os.environ["PAYER_RATIO_WIRED"] = "0"
        ow._live_tuning_inputs = lambda: low_pay
        off_conf = ow.confidence_bias_points()
        off_size = ow.size_multiplier()
        check("live reader: dial OFF restores base for the same low value",
              off_conf == 0.0 and off_size == 1.0,
              (off_conf, off_size))
    finally:
        ow.STATE_FILE = old_state
        ow._live_tuning_inputs = old_inputs
        for k in ("GATE_QUALITY_WIRED", "PAYER_RATIO_WIRED"):
            os.environ.pop(k, None)

# ── 4. timing tally is already wired in Scout (not display-only) ──────────
scanner_src = (BASE / "background_scanner.py").read_text(encoding="utf-8")
tf_src = (BASE / "timing_feedback.py").read_text(encoding="utf-8")
check("Scout scanner reads timing tally for entry and exit decisions",
      "_tf.entry_check(" in scanner_src
      and "_tf.apply_trail_factor(" in scanner_src
      and "_tf.exit_timing_check(" in scanner_src
      and "import timing_feedback as _tf" in scanner_src)
check("timing feedback is rotation-aware per coin",
      'plan["rotation_class"]' in tf_src
      and 'entry_progress_cutoff' in tf_src
      and 'advice_entry' in tf_src
      and 'timing_audit' in tf_src)

# ── 5. live dial files are ON, env override can still roll back ──────────
import plate_wiring as pw
for _k in ("GATE_QUALITY_WIRED", "PAYER_RATIO_WIRED", "CAPTURE_RATIO_WIRED",
           "BURIAL_ALPHA_WIRED", "STALLED_EXIT_WIRED", "TIDE_STATE_WIRED"):
    os.environ.pop(_k, None)
check("all six repo dial files are ON",
      all(pw.dial_on(n) is True for n in pw.DIALS),
      pw.dial_states())
os.environ["CAPTURE_RATIO_WIRED"] = "0"
_cap_off = pw.dial_on("capture_ratio_wired")
os.environ.pop("CAPTURE_RATIO_WIRED", None)
check("capture_ratio_wired rollback works with env=0 without restart",
      _cap_off is False)

# ── 6. capture ratio (Learning plate) wired to compute_delta fill scaling ──
import sqlite3
import auto_adjust as aa
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    ledger = td / "popup_suppressions.jsonl"
    db = td / "ohlcv_cache.db"
    rows = []
    base_day = datetime(2026, 11, 1, tzinfo=timezone.utc)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE ohlcv (pair TEXT, ts INTEGER, open REAL, "
                "high REAL, low REAL, close REAL, volume REAL)")
    for idx in range(36):
        day = base_day + timedelta(hours=12 * idx)
        pair = f"C{idx:02d}/USD"
        rows.append({"ts": day.isoformat(), "pair": pair,
                     "gate": "climb-floor",
                     "rot": day.strftime("%Y-%m-%d-%H-%M")})
        t = day.timestamp()
        con.execute("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                    (pair, int((t - 300) * 1000), 1.0, 1.0, 1.0, 1.0, 100.0))
        con.execute("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                    (pair, int((t + 300) * 1000), 1.0, 1.03, 1.0, 1.02, 100.0))
    con.commit()
    con.close()
    ledger.write_text("\n".join(json.dumps(r) for r in rows) + "\n",
                      encoding="utf-8")
    cap_now = base_day + timedelta(days=20)
    cdoc = gl.causal_capture_ratio(ledger_paths=(ledger,), ohlcv_path=db,
                                   now=cap_now)
    check("causal capture ratio uses closed payer windows and real fill model",
          cdoc["available"] is True and cdoc["n_payers"] == 36
          and 0.5 < cdoc["capture_ratio"] < 1.0,
          cdoc)
    cdoc_open = gl.causal_capture_ratio(ledger_paths=(ledger,), ohlcv_path=db,
                                        now=base_day + timedelta(hours=2))
    check("capture ratio drops still-open 7h windows",
          cdoc_open["available"] is False and cdoc_open["capture_ratio"] == 1.0,
          cdoc_open)

    old_lcr = gl.live_capture_ratio
    try:
        os.environ["CAPTURE_RATIO_WIRED"] = "0"
        gl.live_capture_ratio = lambda *a, **k: 0.5
        base_d, _ = aa.compute_delta(20, 8)
        os.environ["CAPTURE_RATIO_WIRED"] = "1"
        gl.live_capture_ratio = lambda *a, **k: 1.0
        full_d, _ = aa.compute_delta(20, 8)
        gl.live_capture_ratio = lambda *a, **k: 0.5
        half_d, _ = aa.compute_delta(20, 8)
        check("capture_ratio_wired ON: capture value changes alpha output",
              full_d == base_d and abs(half_d - base_d * 0.5) < 1e-9
              and half_d != full_d,
              (base_d, full_d, half_d))
        os.environ["CAPTURE_RATIO_WIRED"] = "0"
        gl.live_capture_ratio = lambda *a, **k: 0.5
        off_d, _ = aa.compute_delta(20, 8)
        check("capture_ratio_wired OFF: same value restores old output",
              off_d == base_d, (base_d, off_d))
    finally:
        gl.live_capture_ratio = old_lcr
        os.environ.pop("CAPTURE_RATIO_WIRED", None)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
