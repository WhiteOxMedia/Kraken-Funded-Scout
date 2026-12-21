"""THE WORTH LADDER's drive (user spec, Oct 5) - the learning ladder
closes the loop: verdict-gated floor candidates, QC agreement on the
same number, the exit-watch preflight, immutable checksummed evidence.
Red-first: every pin here failed against the missing module first."""
import sys
import json, re, sys, hashlib, os, tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

results = []
def check(name, ok, detail=""):
    results.append((name, ok, detail))

import worth_ladder as wl
import scratch_space   # scratch policy: nothing volatile lands in the repo root

# - 0. the sandbox: the evidence dir, the ledger, the armed cell and the
# console state all ride tempdir sinks (no test rows where the machine banks).
_sbx = Path(tempfile.mkdtemp())
wl.EVIDENCE_DIR = _sbx / "evidence"
wl.LEDGER_FILE = wl.EVIDENCE_DIR / "worth_ladder_ledger.jsonl"
wl.CONSOLE_STATE = _sbx / "console_state.json"
_cell = _sbx / "armed_cell.json"
_cell.write_text(json.dumps({"tier": 10000, "worth_floor_frac": 0.25}),
                 encoding="utf-8")
os.environ["WORTH_LADDER_ARMED_CELL"] = str(_cell)
os.environ["WORTH_LADDER_ENABLED"] = "1"

# - 0b. THE SANDBOX-LEAK GUARD (user ask, Oct 8): from here to the tail,
# EVERY write-capable open and every os.replace the drive (and the
# ladder machinery it drives, including the discipline seams) performs
# is recorded; the tail proves none of them touched a live-state path.
# Passive by design — the audit never blocks a write, it JUDGES the
# write log at the end, so the suite's own behavior is unchanged and a
# leak cannot hide behind a swallowed exception.
import io as _io
import builtins as _builtins

def _path_str(p):
    # bytes and PathLike paths are recorded too (CodeRabbit major, amended);
    # int fds carry no attributable path -> None (unrecordable, not hidden:
    # the ladder machinery never writes through a bare fd)
    if isinstance(p, bytes):
        return os.fsdecode(p)
    try:
        v = os.fspath(p)
        return os.fsdecode(v) if isinstance(v, bytes) else v
    except TypeError:
        return None

_WRITTEN = []
_REAL_OPEN = _builtins.open

def _audit_open(file, mode="r", *a, **k):
    try:
        _p = _path_str(file)
        if _p is not None and any(_c in (mode or "") for _c in "wax+"):
            _WRITTEN.append(_p)
    except Exception:
        pass
    return _REAL_OPEN(file, mode, *a, **k)

_builtins.open = _audit_open
_io.open = _audit_open          # Path.write_text/bytes resolve through here
# os.open coverage (CodeRabbit major, amended): fd-level writes must be
# recorded too. Int fds can't be attributed to a path, so they pass
# through unrecorded — the ladder machinery uses path-based APIs only.
_REAL_OSOPEN = os.open

def _audit_osopen(file, flags, *a, **k):
    try:
        _w_flags = (os.O_WRONLY, os.O_RDWR, os.O_APPEND,
                    os.O_CREAT, os.O_TRUNC)
        if any(flags & f for f in _w_flags):
            _p = _path_str(file)
            if _p is None and not isinstance(file, int):
                _p = f"<unattributable:{file!r}>"  # fail-closed: counts as a leak
            if k.get("dir_fd") is not None and _p is not None:
                # a dir_fd-relative path cannot be resolved against cwd -
                # record a marker that fails containment (fail-closed)
                _p = f"<dirfd-relative:{_p}>"
            if _p is not None:
                _WRITTEN.append(_p)
    except Exception:
        pass
    return _REAL_OSOPEN(file, flags, *a, **k)

os.open = _audit_osopen
_REAL_REPLACE = os.replace

def _audit_replace(src, dst, *a, **k):
    try:
        _p = _path_str(dst)
        if _p is not None:
            _WRITTEN.append(_p)
    except Exception:
        pass
    return _REAL_REPLACE(src, dst, *a, **k)

os.replace = _audit_replace

# - 1. THE AGREEMENT PINS (hard rule 1+2)
check("A realized $40, left $0 -> PROVEN", wl.compute_verdict(40.0, 0.0) == "PROVEN")
check("A the unproven shapes: realized 0, loss, or a crumb over",
      wl.compute_verdict(0.0, 505.0) == "UNPROVEN"
      and wl.compute_verdict(-10.0, 0.0) == "UNPROVEN"
      and wl.compute_verdict(40.0, 1.01) == "UNPROVEN")
cand = wl.candidate_floor(0.25, True)
check("A the PROVEN candidate rises by the ladder nudge inside the dial band",
      abs(cand - 0.275) < 1e-9, cand)
check("A the candidate never LOWERS from a single rotation (0.40 at cap)",
      wl.candidate_floor(0.40, True) == 0.40)
check("B the UNPROVEN candidate is the current floor (no change)",
      wl.candidate_floor(0.25, False) == 0.25
      and wl.candidate_floor(0.40, False) == 0.40)

# - 2. THE QC SEAM (hard rule 3): one number, evidence, immutable rows
pay = wl.propose_from_rotation(rotation_id="2026-10-05-12-16", score=80.0,
                               realized_usd=40.0, total_left_usd=0.0,
                               current_floor=0.25)
check("QC the payload carries the verdict, the armed cell and the SAME candidate",
      pay["verdict"] == "PROVEN"
      and abs(pay["candidate_floor"] - 0.275) < 1e-9
      and pay["armed_cell_checksum"].startswith("sha256:")
      and pay["evidence_checksum"].startswith("sha256:"), pay)
_evp = wl.EVIDENCE_DIR / pay["evidence_file"]
_h = "sha256:" + hashlib.sha256(_evp.read_bytes()).hexdigest()
check("QC the evidence checksum verifies the artifact's exact bytes",
      _evp.exists() and _h == pay["evidence_checksum"])
r1 = wl.qc_decide(pay, operator="ops", decision="rejected", reason="not tonight")
check("QC a rejection writes its immutable row and applies NOTHING",
      r1["applied"] is False
      and not wl.CONSOLE_STATE.exists()
      and wl._ledger_rows(kind="qc_decision")[-1]["decision"] == "rejected")
try:
    wl.qc_decide(pay, operator="ops", decision="confirmed")
    check("QC the ledger is immutable (a decided rotation cannot re-decide)", False)
except Exception:
    check("QC the ledger is immutable (a decided rotation cannot re-decide)", True)

# - 3. THE EXIT-WATCH PREFLIGHT (hard rule 4): the sim gates the apply
pay2 = wl.propose_from_rotation(rotation_id="2026-10-05-16-16", score=85.0,
                                realized_usd=60.0, total_left_usd=0.0,
                                current_floor=0.275)
_watch = [{"pair": "A/USD", "entry": 1.0, "size": 5000.0, "goal_pct": 2.0},
          {"pair": "B/USD", "entry": 1.0, "size": 5000.0, "goal_pct": 2.0}]
r3 = wl.qc_decide(pay2, operator="ops", decision="confirmed",
                  watch_rows=_watch, daily_pace=240.0)
check("EXITCH a servable book passes the sim and the apply lands the CANDIDATE number",
      r3["applied"] is True
      and abs(r3["applied_floor"] - pay2["candidate_floor"]) < 1e-9, r3)
check("EXITCH the queued recommendation equals the apply number (QC agreement)",
      r3["applied_floor"] == pay2["candidate_floor"])
check("EXITCH the console dial now carries the applied floor",
      abs(json.loads(wl.CONSOLE_STATE.read_text())["worth_floor_frac"]
          - pay2["candidate_floor"]) < 1e-9)
check("EXITCH the apply artifact + the checksummed ledger row exist",
      (wl.EVIDENCE_DIR / r3["apply_file"]).exists()
      and r3["evidence_checksum"].startswith("sha256:"))
pay3 = wl.propose_from_rotation(rotation_id="2026-10-05-20-16", score=82.0,
                                realized_usd=30.0, total_left_usd=0.0,
                                current_floor=pay2["candidate_floor"])
_tight = [{"pair": "C/USD", "entry": 1.0, "size": 3500.0, "goal_pct": 2.0}]
r4 = wl.qc_decide(pay3, operator="ops", decision="confirmed",
                  watch_rows=_tight, daily_pace=240.0)
check("EXITCH a book the candidate would silence FAILS the preflight",
      r4["applied"] is False and r4.get("exit_watch") == "fail"
      and bool(r4.get("reason")), r4)
check("EXITCH the failed apply left the dial untouched and wrote its evidence",
      abs(json.loads(wl.CONSOLE_STATE.read_text())["worth_floor_frac"]
          - pay2["candidate_floor"]) < 1e-9
      and (wl.EVIDENCE_DIR / r4["preflight_file"]).exists())

# - 4. THE LOOP (hard rule 5): only Proven mints; the flip re-evaluates
_n0 = len(wl._ledger_rows(kind="candidate"))
_e0 = len(list(wl.EVIDENCE_DIR.glob("evidence_*.json")))
wl.propose_from_rotation(rotation_id="2026-10-06-00-16", score=50.0,
                         realized_usd=0.0, total_left_usd=505.0,
                         current_floor=pay2["candidate_floor"])
check("LOOP an unproven rotation mints NO candidate and NO evidence",
      len(wl._ledger_rows(kind="candidate")) == _n0
      and len(list(wl.EVIDENCE_DIR.glob("evidence_*.json"))) == _e0)
flip = wl.reconciler_flip(rotation_id="2026-10-05-08-12",
                          realized_usd=40.0, total_left_usd=0.0,
                          current_floor=pay2["candidate_floor"])
check("C a late realization FLIPS the verdict and mints the candidate",
      flip["flip"] == "proven_by_realization" and flip["verdict"] == "PROVEN"
      and flip["candidate_floor"] > pay2["candidate_floor"], flip)
check("C the reconciler artifact + audit row are checksummed",
      (wl.EVIDENCE_DIR / flip["reconciler_file"]).exists()
      and flip["evidence_checksum"].startswith("sha256:")
      and wl._ledger_rows(kind="verdict_flip")[-1]["rotation_id"]
      == "2026-10-05-08-12")

_flip0 = len(wl._ledger_rows(kind="verdict_flip"))
flip2 = wl.reconciler_flip(rotation_id="2026-10-05-08-12",
                           realized_usd=40.0, total_left_usd=0.0,
                           current_floor=pay2["candidate_floor"])
check("C the reconciler is IDEMPOTENT (a re-run mints nothing new)",
      flip2["flip"] == "proven_by_realization"
      and flip2["reconciler_file"] == flip["reconciler_file"]
      and len(wl._ledger_rows(kind="verdict_flip")) == _flip0)

# - 4b. THE WIRE: the seams ride the live surfaces - discipline ingests
# at the rollover and the cooldown (flag-gated, fail-soft), the cooldown
# runs the reconciler pass, and the discipline plate shows the evidence.
_src = (BASE / "discipline.py").read_text(encoding="utf-8")
check("WIRE the rollover ingests the closed rotation",
      "_worth_ladder_ingest(result)" in _src)
check("WIRE the cooldown ingests the DAY and runs the reconciler pass",
      "_worth_ladder_ingest(_day_result)" in _src
      and "_worth_ladder_reconcile(state)" in _src)
check("WIRE both seams are flag-gated fail-soft helpers",
      "def _worth_ladder_ingest" in _src
      and "def _worth_ladder_reconcile" in _src
      and _src.count("if not _wl.worth_ladder_enabled():") == 2)
_app = (BASE / "app.py").read_text(encoding="utf-8")
check("WIRE the discipline plate shows the ladder evidence",
      "def _worth_ladder_evidence_html" in _app and "{_wl_html}" in _app)
import discipline as _disc
_wl_n0 = len(wl._ledger_rows(kind="candidate"))
_disc._worth_ladder_ingest({"date": "2026-10-05", "rot": "00-04",
                            "score": 90.0, "realized_pnl": 55.0,
                            "total_left": 0.0})
check("WIRE the rollover seam mints under the SAME sandboxed ledger",
      len(wl._ledger_rows(kind="candidate")) == _wl_n0 + 1
      and wl._ledger_rows(kind="candidate")[-1]["rotation_id"]
      == "2026-10-05-00-04")
_disc._worth_ladder_ingest({"date": "2026-10-05", "rot": "04-08",
                            "score": 40.0, "realized_pnl": 0.0,
                            "total_left": 210.0})
check("WIRE the seam gates on the money: an UNPROVEN day mints nothing",
      len(wl._ledger_rows(kind="candidate")) == _wl_n0 + 1)
pay5 = wl.propose_from_rotation(rotation_id="2026-10-05-04-04", score=70.0,
                                realized_usd=25.0, total_left_usd=0.0,
                                current_floor=0.25)
_f5 = wl.reconciler_flip(rotation_id="2026-10-05-04-04", realized_usd=25.0,
                         total_left_usd=0.0, current_floor=0.25)
check("WIRE a minted rotation cannot double-mint through the reconciler",
      _f5["flip"] == "none" and _f5.get("already_minted") is True
      and len(wl._ledger_rows(kind="verdict_flip")) == _flip0)
_wlf0 = len(wl._ledger_rows(kind="verdict_flip"))
_disc._worth_ladder_reconcile({"history": [
    {"date": "2026-10-04", "rot": "20-24", "realized_pnl": 40.0,
     "total_left": 0.0},
    {"date": "2026-10-04", "rot": "16-20", "realized_pnl": -12.0,
     "total_left": 88.0}]})
check("WIRE the reconciler pass flips the proven entry and skips the loss",
      wl._ledger_rows(kind="verdict_flip")[-1]["rotation_id"]
      == "2026-10-04-20-24"
      and len(wl._ledger_rows(kind="verdict_flip")) == _wlf0 + 1)
_disc._worth_ladder_reconcile({"history": [
    {"date": "2026-10-04", "rot": "20-24", "realized_pnl": 40.0,
     "total_left": 0.0}]})
check("WIRE the reconciler pass is idempotent through the wire too",
      len(wl._ledger_rows(kind="verdict_flip")) == _wlf0 + 1)
_es = wl.evidence_summary()
check("WIRE the evidence summary reads the whole paper trail",
      _es["candidates"] == _wl_n0 + 2 and _es["flips"] == _wlf0 + 1
      and len(_es["pending"]) == 2)
os.environ["WORTH_LADDER_ENABLED"] = "0"
_disc._worth_ladder_ingest({"date": "2026-10-05", "rot": "08-12",
                            "score": 95.0, "realized_pnl": 70.0,
                            "total_left": 0.0})
check("WIRE flag off leaves the whole seam inert",
      len(wl._ledger_rows(kind="candidate")) == _wl_n0 + 2)

# - 5. THE FLAG: off = inert (the canary rollout lever)
os.environ["WORTH_LADDER_ENABLED"] = "0"
_n1 = len(wl._ledger_rows(kind="candidate"))
check("FLAG off -> the ladder is inert (no candidates, no rows)",
      wl.propose_from_rotation(rotation_id="x", score=80.0, realized_usd=40.0,
                               total_left_usd=0.0,
                               current_floor=0.25) is None
      and len(wl._ledger_rows(kind="candidate")) == _n1)

# - 12. THE QC AUTO SURFACE (user rule, Dec 16): no operator prompt,
# no confirm/reject buttons. The ladder decides pending candidates by
# its own exit-watch bar, applies passes, drops failures, logs one line
# with the choice and reason, and the console is read-only.
check("QC AUTO the plate mounts the read-only QC surface",
      "def _worth_ladder_qc_controls" in _app
      and _app.count(chr(10) + "    _worth_ladder_qc_controls()") == 1
      and "st.markdown(_discipline_plate(), unsafe_allow_html=True)"
      in _app)
_qc_start = _app.find("def _worth_ladder_qc_controls")
_qc_end = _app.find(chr(10) + "def ", _qc_start + 1)
_qc_body = _app[_qc_start:(_qc_end if _qc_end > -1 else None)]
check("QC AUTO the console no longer asks for a click or shows Decide once",
      "Decide once" not in _app
      and ".button(" not in _qc_body
      and "CONFIRM" not in _qc_body
      and "REJECT" not in _qc_body)
check("QC AUTO the console runs auto_decide_pending and shows reasons read only",
      "auto_decide_pending" in _qc_body
      and "read only" in _qc_body.lower()
      and "reason" in _qc_body)
check("QC AUTO the console wires the gate channel applier automatically",
      "channel_apply" in _qc_body
      and "_tbwq.apply_staged_pool_min" in _qc_body
      and "pool_min" in _qc_body)
# the flag-off pin above disarmed the env: re-arm for the QC section
os.environ["WORTH_LADDER_ENABLED"] = "1"
import logging as _logging
class _QCCapture(_logging.Handler):
    def __init__(self):
        super().__init__(level=_logging.INFO)
        self.lines = []
    def emit(self, record):
        self.lines.append(record.getMessage())
_auto_saved = (wl.EVIDENCE_DIR, wl.LEDGER_FILE, wl.CONSOLE_STATE)
_auto_dir = _sbx / "auto_qc"
wl.EVIDENCE_DIR = _auto_dir / "evidence"
wl.LEDGER_FILE = wl.EVIDENCE_DIR / "worth_ladder_ledger.jsonl"
wl.CONSOLE_STATE = _auto_dir / "console_state.json"
try:
    _auto_watch = [{"pair": "A/USD", "entry": 1.0, "size": 5000.0,
                    "goal_pct": 2.0},
                   {"pair": "B/USD", "entry": 1.0, "size": 5000.0,
                    "goal_pct": 2.0}]
    _p_auto = wl.propose_from_rotation(rotation_id="2026-12-16-auto-pass",
                                       score=80.0, realized_usd=40.0,
                                       total_left_usd=0.0, current_floor=0.25)
    _cap_auto = _QCCapture()
    wl.logger.addHandler(_cap_auto)
    try:
        _auto_res = wl.auto_decide_pending(watch_rows=_auto_watch,
                                           daily_pace=240.0)
    finally:
        wl.logger.removeHandler(_cap_auto)
    check("QC AUTO a candidate that passes the bar applies itself",
          len(_auto_res) == 1 and _auto_res[0]["choice"] == "APPLIED"
          and _auto_res[0]["applied"] is True
          and _auto_res[0]["decision"] == "confirmed"
          and abs(wl.current_floor_frac() - 0.275) < 1e-9
          and _auto_res[0]["operator"] == "auto", (_auto_res, wl.current_floor_frac()))
    check("QC AUTO the pass logs one line with choice and reason",
          len(_cap_auto.lines) == 1
          and "QC AUTO: APPLIED 2026-12-16-auto-pass" in _cap_auto.lines[0]
          and "bar passed" in _cap_auto.lines[0], _cap_auto.lines)
    _auto_sum = wl.evidence_summary()
    check("QC AUTO the pass leaves no pending and stores the reason read-only",
          not _auto_sum["pending"]
          and _auto_sum["qc"][-1].get("reason", "").startswith("bar passed")
          and _auto_sum["qc"][-1].get("operator") == "auto", _auto_sum["qc"][-1])
    _p_fail = wl.propose_from_rotation(rotation_id="2026-12-16-auto-fail",
                                       score=80.0, realized_usd=40.0,
                                       total_left_usd=0.0,
                                       current_floor=wl.current_floor_frac())
    _cap_drop = _QCCapture()
    wl.logger.addHandler(_cap_drop)
    try:
        _drop_res = wl.auto_decide_pending(watch_rows=[], daily_pace=240.0)
    finally:
        wl.logger.removeHandler(_cap_drop)
    check("QC AUTO a candidate that fails the bar drops itself",
          len(_drop_res) == 1 and _drop_res[0]["choice"] == "DROPPED"
          and _drop_res[0]["applied"] is False
          and _drop_res[0]["decision"] == "rejected"
          and "empty watch book" in _drop_res[0]["reason"]
          and abs(wl.current_floor_frac() - 0.275) < 1e-9, _drop_res)
    check("QC AUTO the drop logs one line with choice and reason",
          len(_cap_drop.lines) == 1
          and "QC AUTO: DROPPED 2026-12-16-auto-fail" in _cap_drop.lines[0]
          and "empty watch book" in _cap_drop.lines[0], _cap_drop.lines)
    check("QC AUTO a decided candidate never decides again",
          wl.auto_decide_pending(watch_rows=_auto_watch,
                                 daily_pace=240.0) == []
          and len(_cap_drop.lines) == 1)
    _chan_auto_calls = []
    def _auto_chan_apply():
        _chan_auto_calls.append(1)
        return {"applied": True, "pool_min": 0.30}
    _gp_auto = wl.propose_from_recommendation(
        {"recommendation": 0.30, "n_priced": 6, "stable": True,
         "mode": "walked", "proposal": {"pool_min": 0.30}},
        source="pool_min_weekly", channel="pool_min", week_key="2026-W51")
    _wall_before = wl.current_floor_frac()
    _g_auto = wl.auto_decide_pending(
        watch_rows=_auto_watch, daily_pace=240.0,
        channel_apply={"pool_min": _auto_chan_apply})
    check("QC AUTO a gate channel applies automatically and leaves the worth floor alone",
          len(_g_auto) == 1 and _g_auto[0]["choice"] == "APPLIED"
          and _g_auto[0]["applied"] is True and len(_chan_auto_calls) == 1
          and wl.current_floor_frac() == _wall_before, _g_auto)
finally:
    wl.EVIDENCE_DIR, wl.LEDGER_FILE, wl.CONSOLE_STATE = _auto_saved

# - 13. THE GATE-FLOOR MINT (user ask, Oct 6): the weekly scorer's
# gate-floor recommendations mint as QC candidates - the same evidence
# bundle, the same ledger, the same immutability - so a recommendation
# can only move its floor through qc_decide's exit-watch path, never a
# direct file write. Red-first: these failed against the missing seam.
os.environ["WORTH_LADDER_ENABLED"] = "1"
_gate_rec = {"recommendation": 0.25, "n_priced": 7, "stable": True,
             "mode": "walked",
             "proposal": {"pool_min": 0.25, "n_priced": 7,
                          "net": 412.5, "mode": "walked"}}
_gp = wl.propose_from_recommendation(_gate_rec, source="pool_min_weekly",
                                     channel="pool_min",
                                     week_key="2026-W40")
check("GATE a stable recommendation mints a PROVEN candidate carrying "
      "the gate's OWN number",
      _gp["verdict"] == "PROVEN" and _gp["channel"] == "pool_min"
      and abs(_gp["candidate_floor"] - 0.25) < 1e-9
      and _gp["rotation_id"] == "pool_min_weekly_2026-W40_0.25"
      and _gp["evidence_checksum"].startswith("sha256:"), _gp)
check("GATE the candidate ledger row carries the channel + source the "
      "plate dispatches on",
      wl._ledger_rows(kind="candidate")[-1].get("channel") == "pool_min"
      and wl._ledger_rows(kind="candidate")[-1].get("source")
      == "pool_min_weekly")
_gp2 = wl.propose_from_recommendation(_gate_rec, source="pool_min_weekly",
                                      channel="pool_min", week_key="2026-W40")
check("GATE the mint is idempotent (a re-grade mints no second row)",
      _gp2["rotation_id"] == _gp["rotation_id"]
      and _gp2.get("already_minted") is True
      and len([r for r in wl._ledger_rows(kind="candidate")
               if r.get("rotation_id") == _gp["rotation_id"]]) == 1)
_bad = wl.propose_from_recommendation({"recommendation": 0.25,
                                       "n_priced": 7, "stable": False},
                                      source="pool_min_weekly",
                                      channel="pool_min", week_key="2026-W41")
check("GATE an unstable recommendation mints NOTHING (the scorer's "
      "stability gate is the PROVEN rule)",
      _bad["verdict"] == "UNPROVEN" and bool(_bad.get("reason"))
      and not [r for r in wl._ledger_rows(kind="candidate")
               if str(r.get("rotation_id", "")).startswith(
                   "pool_min_weekly_2026-W41")])
check("GATE an out-of-range bar mints nothing either",
      wl.propose_from_recommendation({"recommendation": 1.5,
                                      "stable": True},
                                     source="pool_min_weekly",
                                     channel="pool_min",
                                     week_key="2026-W41"
                                     )["verdict"] == "UNPROVEN")

_wl_before = wl.current_floor_frac()
_ch_calls = []
def _chan_apply():
    _ch_calls.append(1)
    return {"applied": True, "pool_min": 0.25}
_watch_ok = [{"pair": "A/USD", "entry": 1.0, "size": 5000.0,
              "goal_pct": 2.0},
             {"pair": "B/USD", "entry": 1.0, "size": 5000.0,
              "goal_pct": 2.0}]
_gr = wl.qc_decide(_gp, operator="plate", decision="confirmed",
                   watch_rows=_watch_ok, daily_pace=240.0,
                   channel_apply=_chan_apply)
check("GATE a confirmed gate candidate rides the SAME exit-watch path "
      "and applies ONLY through the channel",
      _gr["applied"] is True and _gr.get("channel") == "pool_min"
      and len(_ch_calls) == 1, _gr)
check("GATE the gate apply NEVER touches the console worth floor",
      wl.current_floor_frac() == _wl_before)
_gr2 = wl.propose_from_recommendation({"recommendation": 0.5,
                                       "n_priced": 6, "stable": True,
                                       "mode": "walked",
                                       "proposal": {"pool_min": 0.5}},
                                      source="pool_min_weekly",
                                      channel="pool_min", week_key="2026-W42")
check("GATE the evidence summary carries each pending candidate's "
      "channel to the plate",
      any(str(p.get("rotation_id")) == _gr2["rotation_id"]
          and p.get("channel") == "pool_min"
          for p in wl.evidence_summary()["pending"]))
_calls_before = len(_ch_calls)
_gr2res = wl.qc_decide(_gr2, operator="plate", decision="confirmed",
                       watch_rows=[], daily_pace=240.0,
                       channel_apply=_chan_apply)
check("GATE the SAME exit-watch gate refuses an unservable book - the "
      "channel never applies",
      _gr2res["applied"] is False and _gr2res.get("exit_watch") == "fail"
      and len(_ch_calls) == _calls_before, _gr2res)
_gr3 = wl.propose_from_recommendation({"recommendation": 0.75,
                                       "n_priced": 6, "stable": True,
                                       "mode": "walked",
                                       "proposal": {"pool_min": 0.75}},
                                      source="pool_min_weekly",
                                      channel="pool_min", week_key="2026-W43")
_gr3res = wl.qc_decide(_gr3, operator="ops", decision="confirmed",
                       watch_rows=_watch_ok, daily_pace=240.0,
                       channel_apply=lambda: {"applied": False,
                                              "reason": "stale - the live "
                                                        "sweep no longer "
                                                        "proposes this bar"})
check("GATE a refusing channel apply surfaces its reason and applies "
      "nothing",
      _gr3res["applied"] is False
      and "stale" in str(_gr3res.get("reason")), _gr3res)
_gr4 = wl.propose_from_recommendation({"recommendation": 1.0,
                                       "n_priced": 6, "stable": True,
                                       "mode": "walked",
                                       "proposal": {"pool_min": 1.0}},
                                      source="pool_min_weekly",
                                      channel="pool_min", week_key="2026-W44")
_gr4res = wl.qc_decide(_gr4, operator="ops", decision="confirmed",
                       watch_rows=_watch_ok, daily_pace=240.0)
check("GATE a pool_min confirm with no registered channel refuses "
      "cleanly",
      _gr4res["applied"] is False
      and "channel" in str(_gr4res.get("reason", "")).lower(), _gr4res)
_gf = wl.propose_from_recommendation({"recommendation": 4, "n_priced": 5,
                                      "stable": True, "mode": "walked",
                                      "proposal": {"weeks": 4,
                                                   "net": 90.0}},
                                     source="fbw_weekly",
                                     channel="fbw_weeks",
                                     week_key="2026-W40")
check("GATE the fbw advice recommendation mints its own channel "
      "candidate",
      _gf["verdict"] == "PROVEN" and _gf["channel"] == "fbw_weeks", _gf)
_gfr = wl.qc_decide(_gf, operator="plate", decision="confirmed",
                    watch_rows=_watch_ok, daily_pace=240.0)
check("GATE a confirmed fbw candidate LEDGERS the hand-apply (the "
      "machinery never edits itself)",
      _gfr.get("applied") is True and _gfr.get("hand_apply") is True
      and wl.current_floor_frac() == _wl_before, _gfr)
try:
    wl.qc_decide(_gp, operator="plate", decision="rejected")
    _gdouble = False
except ValueError:
    _gdouble = True
check("GATE a decided gate candidate can never re-decide (the same "
      "immutability)",
      _gdouble)
os.environ["WORTH_LADDER_ENABLED"] = "0"
check("GATE flag off -> the gate mint is inert too",
      wl.propose_from_recommendation(_gate_rec, source="pool_min_weekly",
                                     channel="pool_min",
                                     week_key="2026-W45") is None)
os.environ["WORTH_LADDER_ENABLED"] = "1"
_app_g = (BASE / "app.py").read_text(encoding="utf-8")
check("GATE the plate's direct Apply is retired - the button queues for "
      "QC",
      "Queue POOL_MIN for worth-ladder QC" in _app_g
      and "mint_gatefloor_candidates" in _app_g
      and _app_g.count("apply_staged_pool_min()") == 0)
_gqc_s = _app_g.find("def _worth_ladder_qc_controls")
_gqc_e = _app_g.find(chr(10) + "def ", _gqc_s + 1)
_gqc_b = _app_g[_gqc_s:(_gqc_e if _gqc_e > -1 else None)]
check("GATE the QC surface dispatches the gate channel's applier on "
      "confirm",
      "channel_apply" in _gqc_b
      and "_tbwq.apply_staged_pool_min" in _gqc_b
      and "pool_min" in _gqc_b)
_tbw_g = (BASE / "tidebar_weekly.py").read_text(encoding="utf-8")
check("GATE the weekly grade mints both sweeps' recommendations into "
      "the ladder",
      "def mint_gatefloor_candidates" in _tbw_g
      and _tbw_g.count("mint_gatefloor_candidates(") >= 2
      and "worth-ladder mint" in _tbw_g)

# - 14. THE CROSS-CHANNEL LINE (user ask, Oct 6): the discipline plate's
# gate-hindsight x ladder-verdict line for the SAME day, the two
# channels' disagreement visible. Red-first: these failed against the
# missing line first.
import giveback_tier_hindsight as _gbh14
from datetime import datetime as _dt14
from zoneinfo import ZoneInfo as _zi14
_MST14 = _zi14("America/Denver")
def _ms14(s):
    return int(_dt14.fromisoformat(s).timestamp() * 1000)
def _tier14(rid, status, at, day, reason="x"):
    return {"rotation_id": rid, "status": status, "applied_at": at,
            "day": day, "before": 1.8, "after": 1.8, "reason": reason}
def _hb14(at, left):
    return {"ex_ms": _ms14(at), "applied": True, "realized": -5.0,
            "left": left, "verdict": "stayed too long - the peak held"}
def _ok14(at):
    # $1 stays below the smallest tier's heal bar ($2 at $1,000), so the
    # mixed-grade fixture is independent of the live contest size.
    return {"ex_ms": _ms14(at), "applied": True, "realized": 1.0,
            "left": 0.0, "verdict": "clean exit"}
_h_proven = [{"date": "2026-10-02", "rot": "00-04",
              "realized_pnl": 55.0, "total_left": 0.0},
             {"date": "2026-10-02", "rot": "04-08",
              "realized_pnl": -12.0, "total_left": 88.0}]
_h_unproven = [{"date": "2026-10-03", "rot": "00-04",
                "realized_pnl": 0.0, "total_left": 210.0},
               {"date": "2026-10-03", "rot": "04-08",
                "realized_pnl": -12.0, "total_left": 88.0}]
_h_one = [{"date": "2026-10-04", "rot": "00-04",
           "realized_pnl": 40.0, "total_left": 0.0}]
_l_dis = _gbh14.day_line(
    [_tier14("giveback-2026-10-02-tier1", "refused",
             "2026-10-02T14:00:00-06:00", "2026-10-02",
             "daily cap spent")],
    [_hb14("2026-10-02T15:00:00-06:00", 400.0),
     _ok14("2026-10-02T16:00:00-06:00")], {}, _h_proven)
check("XCH a refused tier that PAID FOR it on a day the ladder PROVED -> DISAGREE",
      "DISAGREE" in _l_dis and "paid for" in _l_dis
      and "1/2 proven" in _l_dis and "handed back" in _l_dis, _l_dis)
_l_rm = _gbh14.day_line(
    [_tier14("giveback-2026-10-03-tier1", "applied",
             "2026-10-03T14:00:00-06:00", "2026-10-03")],
    [_hb14("2026-10-03T15:00:00-06:00", 400.0)], {}, _h_unproven)
check("XCH a right-moment re-arm on a day the ladder could NOT prove -> DISAGREE",
      "DISAGREE" in _l_rm and "right moment" in _l_rm
      and "0/2 proven" in _l_rm, _l_rm)
_l_ag = _gbh14.day_line(
    [_tier14("giveback-2026-10-04-tier1", "applied",
             "2026-10-04T14:00:00-06:00", "2026-10-04")],
    [_hb14("2026-10-04T15:00:00-06:00", 400.0)], {}, _h_one)
check("XCH a right-moment re-arm on a PROVEN day -> agree, no flag",
      "DISAGREE" not in _l_ag and "agree" in _l_ag, _l_ag)
_l_nu = _gbh14.day_line(
    [_tier14("giveback-2026-10-05-tier1", "refused",
             "2026-10-05T14:00:00-06:00", "2026-10-05")],
    [_ok14("2026-10-05T15:00:00-06:00")], {}, _h_one)
check("XCH a mixed grade shows both reads with NO flag either way",
      "mixed" in _l_nu and "DISAGREE" not in _l_nu
      and "agree" not in _l_nu, _l_nu)
_l_nr = _gbh14.day_line(
    [_tier14("giveback-2026-10-01-tier1", "refused",
             "2026-10-01T14:00:00-06:00", "2026-10-01",
             "daily cap spent")],
    [_hb14("2026-10-01T15:00:00-06:00", 400.0)], {}, [])
check("XCH a day with no ladder rotations reads 'no rotations on record' - no fake flag",
      "no rotations on record" in _l_nr and "DISAGREE" not in _l_nr
      and "paid for" in _l_nr, _l_nr)

_l_open = _gbh14.day_line(
    [_tier14("giveback-2026-10-02-tier1", "applied",
             "2026-10-02T14:00:00-06:00", "2026-10-02")],
    [_hb14("2026-10-02T15:00:00-06:00", 400.0)], {}, _h_proven,
    now=_dt14(2026, 10, 2, 20, 0, tzinfo=_MST14))
check("XCH a tier whose window is still live reads 'unproven' - never a flag",
      "unproven" in _l_open and "DISAGREE" not in _l_open
      and "agree" not in _l_open, _l_open)
_l_sil = _gbh14.day_line(
    [_tier14("giveback-2026-09-29-tier1", "applied",
             "2026-09-29T14:00:00-06:00", "2026-09-29")], [], {},
    _h_proven)
check("XCH silence (no banked trade followed) reads without a flag",
      "silence" in _l_sil and "DISAGREE" not in _l_sil
      and "agree" not in _l_sil, _l_sil)
check("XCH no spent tiers -> the line disappears (the plate stays byte-stable)",
      _gbh14.day_line([], [], {}, _h_proven) == ""
      and _gbh14.day_line(None, [], {}, _h_proven) == "")
_gbh14_src = (BASE / "giveback_tier_hindsight.py").read_text(encoding="utf-8")
check("XCH the cross-channel core lives in the hindsight module (import-safe, pure)",
      "def day_line" in _gbh14_src
      and "compute_verdict" in _gbh14_src)
check("XCH the plate mounts the line beneath the ladder's evidence lines",
      "def _gate_ladder_line" in _app_g
      and "_gl_html = _gate_ladder_line()" in _app_g
      and _app_g.count("{_gl_html}") == 1
      and _app_g.find("{_gl_html}") > _app_g.find("{_wl_html}")
      and "def day_line" in _gbh14_src)

# - 15. THE SANDBOX-LEAK VERDICT (the guard's tail, user ask, Oct 8):
# the drive's write log is judged — every write must have landed in the
# tempdir sandbox or the scratch policy's own report file (volatile by
# policy, never machine state). ONE leak is a FAIL: a drive that writes
# the repo's live files would corrupt the machine's real ladder state,
# ledger and console dial from inside a 'test'.
# CodeRabbit major, amended: containment is judged on RESOLVED paths,
# not string prefixes — 'sbx\\..\\live.json' survives a startswith test
# but collapses to a live-state path under resolution (CodeRabbit major,
# cured in-commit), and a symlink INTO the sandbox escapes abspath but
# not realpath (CodeRabbit major, cured in-commit: both roots and every
# recorded path go through realpath). An unresolvable path is a leak
# (fail-closed).
_sbx_r = os.path.realpath(str(_sbx))
_scratch_r = os.path.realpath(str(BASE / "scratch"))

def _contained(w):
    try:
        if w.startswith("<"):  # unattributable/dirfd markers: fail-closed
            return False
        r = os.path.realpath(str(w))
        return any(os.path.commonpath([r, root]) == root
                   for root in (_sbx_r, _scratch_r))
    except Exception:
        return False

_leaks = [w for w in _WRITTEN if not _contained(w)]
check("SANDBOX-LEAK the drive wrote ZERO live-state paths (every write "
      "landed in the tempdir sandbox or the scratch policy's report)",
      not _leaks,
      f"{len(_WRITTEN)} writes audited; leaks: {sorted(set(_leaks))[:5]}")
check("SANDBOX-LEAK the audit is not vacuous (the drive really did "
      "write through the guard, into the sandbox)",
      len(_WRITTEN) > 0
      and any(_contained(w) and os.path.commonpath(
          [os.path.realpath(str(w)), _sbx_r]) == _sbx_r for w in _WRITTEN),
      f"writes recorded: {len(_WRITTEN)}")

# - 16. THE GUARD'S OWN RED PROOF (user ask, Oct 8): a leak guard that
# drifted open — a containment root added for convenience, a startswith
# prefix instead of realpath, a swallowed exception — would pass every
# future leak silently. The drive proves the verdict machinery is
# MARGINAL, in both directions, against synthetic entries (fakes in a
# copy of _WRITTEN — the real log is untouched, since the tail verdict
# above already consumed it and one fake leak here would fail the
# drive's own gate). No filesystem gaming: the fakes are PATH STRINGS —
# the same inputs the audit records — so every judge is exercised
# directly, and every real write the shim recorded is proven OFF the
# log in the tail (already green above).
_live_leak = str(BASE / "worth_ladder_state.json")   # a REAL live-state path
_check = _contained(_live_leak)
check("GUARD-PROOF the judge FAILs a REAL live-state path (the repo "
      "root is not a containment root)",
      _check is False, f"contained={_check} for {_live_leak}")
_check = _contained(str(_sbx / "write.json"))
check("GUARD-PROOF the judge PASSes a real sandbox path (marginal "
      "both directions — a drifted-open judge can't slip this by)",
      _check is True, f"contained={_check}")
# the CodeRabbit-class escape the realpath cure exists for: a '..'-shaped
# string that COLLAPSES onto a live-state path under resolution — a
# startswith/'prefix root' judge would call it contained
_check = _contained(os.path.join(str(_sbx), "..", "worth_ladder_state.json"))
check("GUARD-PROOF the '..'-shaped escape is refused (collapse-to-live "
      "dies under realpath — the CodeRabbit cure stays cured)",
      _check is False, f"contained={_check}")
_check = _contained("<unattributable:9>")
check("GUARD-PROOF the fail-closed markers are refused (an "
      "unattributable record is a leak, never waved through)",
      _check is False, f"contained={_check}")
# THE INJECTED-LEAK DYNAMICS (the ask, literal): the verdict's margin
# is `not _leaks` on _WRITTEN — proven live by computing the verdict
# over a fake-leak-injected COPY and over the clean log, so a judge
# that drifted open (everything contained) would fail 16.4 and a
# verdict wired to a constant would fail 16.5.
_inj = _WRITTEN + [_live_leak]
_inj_leaks = [w for w in _inj if not _contained(w)]
check("GUARD-PROOF the injected fake leak IS detected (the verdict "
      "over the injected copy fails exactly the injected path)",
      _inj_leaks == [_live_leak],
      f"inj_leaks={_inj_leaks[:3]} (want exactly [{_live_leak}])")
_clean_dynamics = not [w for w in _WRITTEN if not _contained(w)]
check("GUARD-PROOF the injected dynamics are MARGINAL (clean log -> "
      "zero-leak verdict; +1 fake -> fail — a constant-True verdict "
      "cannot satisfy both)",
      _clean_dynamics is True and _inj_leaks != [],
      f"clean={_clean_dynamics} injected_leaks={len(_inj_leaks)}")
_snapshot = list(_WRITTEN)
check("GUARD-PROOF the real write log is untouched by the proof (the "
      "fakes live in copies — the tail verdict above judged the true "
      "log)",
      _WRITTEN == _snapshot and _live_leak not in _WRITTEN,
      f"len(before)={len(_snapshot)} len(now)={len(_WRITTEN)}")
#
# 16.8 THE SOURCE PIN (Copilot's medium on the section-16 commit, cured
# in-amend): the injected dynamics recompute the judge, but the LIVE
# verdict could drift away from this machinery — hardcoded to pass, or
# recomputed from a different (weaker) predicate — while 16.1-16.7
# stayed green. So the pin reads the drive's OWN SOURCE and proves the
# live verdict consumes the same scout: the verdict's ok-slot must be
# the source text `not _leaks`, and _leaks must be derived as `[w for w
# in _WRITTEN if not _contained(w)]` — the exact predicate 16.5/16.6
# exercise. A verdict swapped for a constant, a check() call with a
# literal True in the verdict slot, or a _leaks computed elsewhere all
# flunk this pin in the same run.
_src = (BASE / "test_worthladder.py").read_text(encoding="utf-8")
_verdict_slot = re.search(
    r'SANDBOX-LEAK the drive wrote ZERO[^\n]*\n[^\n]*\n\s*(not _leaks)',
    _src)
check("GUARD-PROOF the LIVE verdict consumes the injected machinery "
      "(source pin: the verdict's ok-slot is `not _leaks`, computed "
      "from the same _contained predicate 16.5/16.6 exercise — a "
      "hardcoded-true verdict would flunk this pin)",
      _verdict_slot is not None and _verdict_slot.group(1)
      == "not _leaks",
      f"verdict_slot={(_verdict_slot.group(1) if _verdict_slot else None)!r}")
_leaks_line = re.search(
    r'_leaks\s*=\s*\[w for w in _WRITTEN if not _contained\(w\)\]', _src)
check("GUARD-PROOF the leak list stays wired to the audited log "
      "(source pin: `_leaks = [w for w in _WRITTEN if not "
      "_contained(w)]` exists verbatim — the live verdict cannot be "
      "recomputed from a weaker predicate without this line moving)",
      _leaks_line is not None,
      f"found={bool(_leaks_line)}")

# the leak audit's env arm: every env store above is restored before
# the drive exits (the audit reads the whole file; one finally covers
# all four stores, and the process's own env dies with it anyway)
try:
    pass
finally:
    _builtins.open = _REAL_OPEN
    _io.open = _REAL_OPEN
    os.open = _REAL_OSOPEN
    os.replace = _REAL_REPLACE
    try:
        del os.environ["WORTH_LADDER_ENABLED"]
        del os.environ["WORTH_LADDER_ARMED_CELL"]
    except Exception:
        pass

fails = [r for r in results if not r[1]]
scratch_space.report_temp('worthladder_check.txt').write_text(
    "\n".join(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{d}]" if d and not ok else "")
              for name, ok, d in results) + "\n", encoding="utf-8")
print(f"RESULT: {len(results) - len(fails)} passed, {len(fails)} failed")


def main():
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    sys.exit(main())
