"""Tests for the weekly Overwatch gate-learning loop.

Covers:
  - telemetry dedupe (MAX-B per rotation), per-gate share vs base rate,
    window payer ratio r, enough windows + gap, one gate one change
  - both-halves ledger-tape test: accept only when money rises on BOTH halves
  - one-line decision log with date, gate, change, numbers, accepted/rejected
  - rejected changes leave live rule files alone; accepted ones write them
  - weekly idempotency and fail-soft console reader
  - app shows latest proposal + last decisions inside Gate quality dropdown,
    and Overwatch has the weekly hook + gate-learning request
"""
import json
import math
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import overwatch_gate_learning as gl

PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone(timedelta(hours=-7)))


def ev(rid, ts, gate_rows, event="auto_adjust", top_b=None, top_p=None):
    pg = [{"gate": g, "B_g": b, "P_g": p} for g, b, p in gate_rows]
    b_tot = sum(b for _, b, _ in gate_rows)
    p_tot = sum(p for _, _, p in gate_rows)
    return {
        "event": event, "rotation_id": rid,
        "timestamp": ts.isoformat(),
        "B": b_tot if top_b is None else top_b,
        "P": p_tot if top_p is None else top_p,
        "per_gate": pg,
    }


def telemetry_loosen_fixture():
    rows = []
    for i in range(21):
        ts = NOW - timedelta(hours=4 * (21 - i))
        rows.append(ev(f"r{i}", ts, [
            ("climb-floor", 4, 2),
            ("other-gate", 4, 0),
        ]))
    # duplicate re-emission of the same rotation with a SMALLER B must lose
    rows.append(ev("r0", NOW - timedelta(hours=80), [
        ("climb-floor", 1, 0), ("other-gate", 1, 0)]))
    # zero-B pad row must be ignored
    rows.append(ev("pad", NOW - timedelta(hours=1), [], top_b=0, top_p=0))
    # an unrelated event must be ignored
    rows.append({"event": "other", "rotation_id": "x",
                 "timestamp": NOW.isoformat(), "per_gate": []})
    return rows


# ── 1. stats + dedupe + proposal ───────────────────────────────────────
evs = telemetry_loosen_fixture()
stats = gl.compute_weekly_stats(evs, now=NOW)
check("dedupes rotation windows to MAX-B snapshot (21 windows, zero-B ignored)",
      stats["windows"] == 21 and stats["burials"] == 21 * 8,
      (stats["windows"], stats["burials"]))
check("base rate uses all windows: P/B = 42/168 = 0.25",
      abs(stats["base_share"] - 0.25) < 1e-9
      and abs(stats["base_r"] - 0.25) < 1e-9, stats["base_share"])
cf = stats["gates"]["climb-floor"]
check("gate row carries refusal windows, would-pay windows, B/P and gap",
      cf["windows"] == 21 and cf["paid_windows"] == 21
      and cf["burials"] == 84 and cf["payers"] == 42
      and abs(cf["payer_share"] - 0.5) < 1e-9
      and abs(cf["gap"] - 0.25) < 1e-9, cf)
check("every rotation window carries r = P/B",
      abs(stats["mean_window_r"] - 0.25) < 1e-9
      and stats["low_windows"] == 0, stats["low_windows"])
prop = gl.choose_proposal(stats)
check("worse-than-base gate yields ONE loosen proposal for ONE gate",
      prop is not None and prop["gate"] == "climb-floor"
      and prop["action"] == "loosen" and prop["direction"] == "loosen",
      prop and (prop["gate"], prop["action"]))
check("proposal states sample size and gap",
      prop["sample"]["windows"] == 21
      and prop["sample"]["burials"] == 84
      and prop["sample"]["payers"] == 42
      and abs(prop["gap"] - 0.25) < 1e-9
      and "climb-floor" in prop["reason"] and "gap" in prop["reason"],
      prop["sample"])
check("climb-floor loosen is the floor-cushion x0.90 change",
      prop["parameter"] == "floor_cushion"
      and abs(prop["factor"] - 0.90) < 1e-9
      and "floor cushion" in prop["change"], prop["change"])

# Tighten branch: gate's refusal share is clearly BELOW base with enough windows.
tight_rows = []
for i in range(21):
    ts = NOW - timedelta(hours=4 * (21 - i))
    gr = [("climb-floor", 8, 0)]
    if i < 10:
        gr.append(("other-gate", 4, 4))
    tight_rows.append(ev(f"t{i}", ts, gr))
tstats = gl.compute_weekly_stats(tight_rows, now=NOW)
tprop = gl.choose_proposal(tstats)
check("gate clearly below base (enough windows) yields TIGHTEN",
      tprop is not None and tprop["gate"] == "climb-floor"
      and tprop["action"] == "tighten" and tprop["factor"] > 1.0,
      tprop and (tprop["gate"], tprop["action"], tprop["factor"]))

# Window-r trigger when no single gate clears the gate gap.
syn = {
    "week": "2026-W51", "generated_at": NOW.isoformat(),
    "windows": 21, "low_windows": 21, "base_share": 0.25, "base_r": 0.25,
    "mean_window_r": 0.10, "base_window_share": 0.5,
    "gate_rows": [{"gate": "busy", "burials": 50, "payers": 10,
                   "windows": 21, "paid_windows": 8, "payer_share": 0.2,
                   "gap": -0.05, "window_share": 0.38, "window_gap": 0.0}],
}
# gap -0.05 fails the strict < check? abs == gap_min qualifies; use smaller gap
syn["gate_rows"][0]["gap"] = -0.01
wprop = gl.choose_proposal(syn)
check("window payer ratio r below base for enough windows -> TIGHTEN busiest gate",
      wprop is not None and wprop["trigger"] == "window_r"
      and wprop["action"] == "tighten" and wprop["gate"] == "busy",
      wprop and wprop.get("trigger"))

# Not enough windows -> no proposal even with a big gap.
few = gl.compute_weekly_stats(evs[:10], now=NOW)
check("not enough windows -> no proposal",
      gl.choose_proposal(few) is None,
      (few["windows"], gl.choose_proposal(few)))

# ── 2. both-halves ledger tape, real OHLCV read-only fixture ────────────
def make_tape_fixture(tmp, second_half_loses=False):
    tmp = Path(tmp)
    ledger = tmp / "popup_suppressions.jsonl"
    rows = []
    # 2 rows in first half (Jan), 2 rows in second half (Feb), all climb-floor
    # loosen marginal (floor distance 1.9% sits between new 1.8 and old 2.0).
    specs = [
        ("AAA/USD", "2026-01-05T00:00:00+00:00", "2026-01-05-00-04"),
        ("BBB/USD", "2026-01-06T00:00:00+00:00", "2026-01-06-00-04"),
        ("CCC/USD", "2026-02-05T00:00:00+00:00", "2026-02-05-00-04"),
        ("DDD/USD", "2026-02-06T00:00:00+00:00", "2026-02-06-00-04"),
    ]
    for pair, ts, rot in specs:
        rows.append({
            "ts": ts, "pair": pair, "gate": "climb-floor", "rot": rot,
            "quick": 60.0, "floor": 93.0,
            "detail": "floor $1.0 (flat, strength 5) 1.9% below — "
                      "cushion needs 2.0% — no clear escape route",
            "climb": {"climb_floor_dist_pct": 1.9,
                      "climb_floor_dir": "flat",
                      "climb_room_pct": 8.0, "climb_required_pct": 6.0,
                      "climb_er_pctile": 0.8, "climb_vol_pctile": 0.5},
        })
    ledger.write_text("\n".join(json.dumps(r) for r in rows) + "\n",
                      encoding="utf-8")
    db = tmp / "ohlcv_cache.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE ohlcv (pair TEXT, ts INTEGER, open REAL, "
                "high REAL, low REAL, close REAL, volume REAL)")
    for idx, (pair, ts, _rot) in enumerate(specs):
        t = datetime.fromisoformat(ts).timestamp()
        pre_ms = int((t - 300) * 1000)
        bar_ms = int((t + 300) * 1000)
        lose = second_half_loses and pair in ("CCC/USD", "DDD/USD")
        if lose:
            con.execute("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                        (pair, pre_ms, 1.0, 1.0, 1.0, 1.0, 100.0))
            con.execute("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                        (pair, bar_ms, 1.0, 1.004, 0.98, 0.99, 100.0))
        else:
            con.execute("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                        (pair, pre_ms, 1.0, 1.0, 1.0, 1.0, 100.0))
            con.execute("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                        (pair, bar_ms, 1.0, 1.02, 1.0, 1.018, 100.0))
    con.commit()
    con.close()
    climb_rules = tmp / "climb_rules.json"
    climb_rules.write_text("{}", encoding="utf-8")
    console_state = tmp / "console_state.json"
    console_state.write_text('{"climb_strictness": 1.0}', encoding="utf-8")
    return ledger, db, climb_rules, console_state


with tempfile.TemporaryDirectory() as td:
    ledger, db, cr, cs = make_tape_fixture(td, second_half_loses=False)
    t_ok = gl.evaluate_on_tape(
        prop, ledger_paths=(ledger,), ohlcv_path=db,
        climb_rules_path=cr, console_state_path=cs)
    h1, h2 = t_ok["halves"]["first"], t_ok["halves"]["second"]
    check("tape: loosen admits marginal rows; money UP on both halves -> PASS",
          t_ok["passed"] and t_ok["both_halves_up"]
          and h1["added"] == 2 and h2["added"] == 2
          and h1["delta_usd"] > 0 and h2["delta_usd"] > 0, t_ok)
    check("tape: money is compared against the current gate rule per half",
          abs(h1["proposed_usd"] - h1["baseline_usd"] - h1["delta_usd"]) < 0.02
          and h1["baseline_usd"] == 0.0, (h1["baseline_usd"], h1["proposed_usd"]))

with tempfile.TemporaryDirectory() as td:
    ledger, db, cr, cs = make_tape_fixture(td, second_half_loses=True)
    t_bad = gl.evaluate_on_tape(
        prop, ledger_paths=(ledger,), ohlcv_path=db,
        climb_rules_path=cr, console_state_path=cs)
    check("tape: second half loses money -> REJECT (both halves not up)",
          not t_bad["passed"] and not t_bad["both_halves_up"]
          and t_bad["halves"]["first"]["money_up"]
          and not t_bad["halves"]["second"]["money_up"], t_bad["reason"])

# ── 3. decision log + live-rule write only on pass ──────────────────────
def fake_tape(passed):
    def _fn(proposal):
        return {
            "tape": "fixture", "gate": proposal["gate"],
            "action": proposal["action"], "change": proposal["change"],
            "halves": {
                "first": {"baseline_usd": 0.0, "proposed_usd": 5.0,
                          "delta_usd": 5.0, "added": 1, "removed": 0,
                          "changed": 1, "money_up": True},
                "second": {"baseline_usd": 0.0,
                           "proposed_usd": (4.0 if passed else -2.0),
                           "delta_usd": (4.0 if passed else -2.0),
                           "added": 1, "removed": 0,
                           "changed": 1, "money_up": passed},
            },
            "both_halves_up": bool(passed), "passed": bool(passed),
            "reason": "money up on both halves" if passed else "second half did not go up",
        }
    return _fn


def write_telemetry(path, events):
    Path(path).write_text("\n".join(json.dumps(e) for e in events) + "\n",
                          encoding="utf-8")


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    tel = td / "telemetry.jsonl"
    write_telemetry(tel, telemetry_loosen_fixture())
    state_p = td / "state.json"
    dec_p = td / "decisions.jsonl"
    rules_p = td / "overwatch_gate_rules.json"
    climb_p = td / "climb_rules.json"
    climb_p.write_text("{}", encoding="utf-8")
    out = gl.run_weekly(
        now=NOW, force=True, telemetry_path=tel, state_path=state_p,
        decisions_path=dec_p, rules_path=rules_p, climb_rules_path=climb_p,
        tape_eval=fake_tape(True))
    lp = out["latest_proposal"]
    check("accepted pass writes latest proposal + decision in state",
          lp["gate"] == "climb-floor" and lp["decision"] == "accepted"
          and lp["applied"] and out["last_run_week"] == "2026-W51", lp["decision"])
    check("accepted pass writes the live rule override + climb_rules.json",
          rules_p.exists() and climb_p.exists()
          and json.loads(rules_p.read_text())["rules"]["climb-floor"]["action"] == "loosen"
          and abs(json.loads(climb_p.read_text())["floor_cushion"]["flat"] - 0.9) < 1e-9,
          json.loads(climb_p.read_text()))
    dlines = dec_p.read_text(encoding="utf-8").splitlines()
    drec = json.loads(dlines[0])
    line = drec["line"]
    check("decision log is ONE line with date, gate, change, numbers, ACCEPTED",
          len(dlines) == 1 and "\n" not in line
          and "2026-12-16" in line and "gate=climb-floor" in line
          and "change=loosen floor cushion x0.90" in line
          and "w=21" in line and "gap=+0.250" in line
          and "ACCEPTED" in line, line)
    check("logged record carries structured numbers + accepted/rejected field",
          drec["decision"] == "accepted" and drec["sample"]["windows"] == 21
          and abs(drec["gap"] - 0.25) < 1e-9 and drec["test"]["passed"] is True,
          drec.get("decision"))
    again = gl.run_weekly(
        now=NOW, force=False, telemetry_path=tel, state_path=state_p,
        decisions_path=dec_p, rules_path=rules_p, climb_rules_path=climb_p,
        tape_eval=fake_tape(True))
    check("weekly loop runs once per ISO week without force",
          again.get("skipped") is True
          and len(dec_p.read_text(encoding="utf-8").splitlines()) == 1,
          again.get("skipped"))
    console = gl.read_console_state(state_path=state_p, decisions_path=dec_p)
    check("console reader returns latest proposal + recent decisions",
          console["latest_proposal"]["gate"] == "climb-floor"
          and len(console["decisions"]) == 1
          and "ACCEPTED" in console["decisions"][0]["line"], console["decisions"][0]["line"])

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    tel = td / "telemetry.jsonl"
    write_telemetry(tel, telemetry_loosen_fixture())
    state_p = td / "state.json"
    dec_p = td / "decisions.jsonl"
    rules_p = td / "overwatch_gate_rules.json"
    climb_p = td / "climb_rules.json"
    climb_p.write_text('{"floor_cushion": {"flat": 1.0}, "_marker": 1}',
                       encoding="utf-8")
    before = climb_p.read_text(encoding="utf-8")
    out = gl.run_weekly(
        now=NOW, force=True, telemetry_path=tel, state_path=state_p,
        decisions_path=dec_p, rules_path=rules_p, climb_rules_path=climb_p,
        tape_eval=fake_tape(False))
    lp = out["latest_proposal"]
    check("rejected proposal keeps gate as is (no live rule files touched)",
          lp["decision"] == "rejected" and not rules_p.exists()
          and climb_p.read_text(encoding="utf-8") == before,
          lp.get("applied"))
    line = json.loads(dec_p.read_text(encoding="utf-8").splitlines()[0])["line"]
    check("rejected decision logged in one line with numbers + REJECTED",
          "REJECTED" in line and "gate=climb-floor" in line
          and "w=21" in line and "h1=+5.00" in line and "h2=-2.00" in line,
          line)

# no proposal path logs one line and writes no rule files
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    tel = td / "telemetry.jsonl"
    write_telemetry(tel, telemetry_loosen_fixture()[:8])
    state_p = td / "state.json"
    dec_p = td / "decisions.jsonl"
    rules_p = td / "overwatch_gate_rules.json"
    out = gl.run_weekly(now=NOW, force=True, telemetry_path=tel,
                        state_path=state_p, decisions_path=dec_p,
                        rules_path=rules_p, climb_rules_path=td / "climb_rules.json")
    line = json.loads(dec_p.read_text(encoding="utf-8").splitlines()[0])["line"]
    check("no qualifying gate: NO_PROPOSAL logged, no rule file written",
          out["last_decision"]["decision"] == "no_proposal"
          and "NO_PROPOSAL" in line and not rules_p.exists(),
          line)

# ── 4. app + Overwatch wiring source checks ─────────────────────────────
app_src = (BASE / "app.py").read_text(encoding="utf-8")
gate_start = app_src.index("def _render_gate_quality(")
gate_end = app_src.index("\ndef _window_pay_recent(", gate_start)
gate_src = app_src[gate_start:gate_end]
check("console Gate quality dropdown shows latest proposal and last decisions",
      "read_console_state" in gate_src
      and "OVERWATCH GATE LEARNING — LATEST PROPOSAL" in gate_src
      and "LAST DECISIONS" in gate_src
      and "latest_proposal" in gate_src)
check("plates no longer claim 'DISPLAY ONLY' and keep the failed-buy-filter fact",
      "DISPLAY ONLY" not in gate_src
      and "tested as a buy filter and failed" in app_src
      and "learning inputs for Overwatch" in app_src)
ow_src = (BASE / "overwatch_optimizer.py").read_text(encoding="utf-8")
check("Overwatch weekly job calls the gate-learning loop",
      "def _ow_gate_learning" in ow_src
      and "_ow_gate_learning()" in ow_src
      and "run_weekly" in ow_src
      and 'job == "gate-learning"' in ow_src)
check("Overwatch request list includes gate-learning",
      '"gate-learning"' in ow_src)

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
