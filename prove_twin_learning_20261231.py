"""PROVE THE TWO TRUE-TWIN LEARNING GAPS (Dec 31 2026).

Gap 1: the twin's four regime profiles update from its own closed trades
       through the same learner chain live reads, and a fresh run starts
       from the same state live would start from.
Gap 2: learner state written by one twin run is read back by the next run
       (Overwatch knobs, mistake memory, survival guard, combo scoreboard,
       knob log), with every file inside the per-run twin folder.

Run:
  python prove_twin_learning_20261231.py
  python prove_twin_learning_20261231.py --state-dir <folder> --worker-day 137
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_JSON = ROOT / "TWIN_LEARNING_PROOF_2026_12_31.json"
BASE_SETTING = json.loads(
    (ROOT / "racer_config.json").read_text(encoding="utf-8"))["active_setting"]


def _env_for(d: Path) -> dict:
    return {
        "SCOUT_OVERWATCH_STATE": d / "overwatch_state.json",
        "SCOUT_OVERWATCH_LEARNING": d / "overwatch_learning.json",
        "SCOUT_HINDSIGHT_LOG": d / "overwatch_hindsight.jsonl",
        "SCOUT_HINDSIGHT_CURSOR": d / "overwatch_hindsight_cursor.json",
        "SCOUT_HINDSIGHT_NUMBER": d / "contest_account.json",
        "SCOUT_PROFIT_GUARD_STATE": d / "profit_guard_state.json",
        "SCOUT_META_STATE": d / "meta_layers_state.json",
        "SCOUT_DISCIPLINE_STATE": d / "discipline_state.json",
        "SCOUT_DISCIPLINE_SUPPRESSIONS": d / "popup_suppressions.jsonl",
        "SCOUT_DISCIPLINE_VOICE": d / "voice_log.jsonl",
        "SCOUT_SURVIVAL_GUARD_STATE": d / "survival_guard_state.json",
        "SCOUT_GATE_LEARNING_STATE": d / "overwatch_gate_learning.json",
        "SCOUT_GATE_DECISIONS": d / "overwatch_gate_decisions.jsonl",
        "SCOUT_GATE_RULES": d / "overwatch_gate_rules.json",
        "SCOUT_CLIMB_RULES": d / "climb_rules.json",
        "SCOUT_GATE_TELEMETRY": d / "gate_telemetry.jsonl",
        "SCOUT_GATE_LEDGERS": d / "popup_suppressions.jsonl",
        "SCOUT_AUTO_ADJUST_DIR": d / "auto_adjust",
        "SCOUT_KNOB_LOG": d / "knob_log.jsonl",
        "SCOUT_CONTEST_ACCOUNT_FILE": d / "contest_account.json",
        "SCOUT_CONTEST_TRADES_FILE": d / "contest_trades.jsonl",
        "SCOUT_LIVE_TRADES_FILE": d / "live_trades.jsonl",
        "SCOUT_POPUPS_FILE": d / "popups.jsonl",
        "SCOUT_COMBO_SCOREBOARD": d / "contest_combo_scoreboard.json",
        "SCOUT_TWIN_STATE_DIR": d,
    }


def _set_env(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for k, v in _env_for(d).items():
        os.environ[k] = str(v)


def _state_files(d: Path) -> dict:
    names = ("overwatch_state.json", "overwatch_learning.json",
             "survival_guard_state.json", "contest_combo_scoreboard.json",
             "knob_log.jsonl", "meta_layers_state.json",
             "profit_guard_state.json", "discipline_state.json")
    return {n: (d / n).exists() for n in names}


def _phase1(d: Path) -> dict:
    """Run 1: starts a contest, closes trades, ends the contest."""
    _set_env(d)
    d.mkdir(parents=True, exist_ok=True)
    import twin_learners as tl
    import survival_guard as sg
    ts0 = datetime(2026, 6, 1, 15, 0, tzinfo=timezone.utc).timestamp()
    tl.init_account(1000.0, 1000.0, now=datetime.fromtimestamp(ts0, timezone.utc))
    rb0 = tl.read_back(BASE_SETTING)
    guard_state = None
    cash = 1000.0
    for i, net in enumerate((-1.5, -2.0, -1.25, 2.5, 3.0, 4.0)):
        ts = ts0 + i * 3600
        cash += net
        g = sg.Guard(cfg=None, path=None, state=guard_state)
        g.on_trade(net, cash, 1000.0,
                   now=datetime.fromtimestamp(ts, timezone.utc),
                   persist=False)
        guard_state = g.state
        tl.after_close(ts=ts, trade_id=f"P1_{i}", pair="ZEC/USD",
                       entry=100.0, exit_px=100.0 + net, size=10.0,
                       net=net, cash=cash, P=1000.0, closed_by="trend",
                       goal_pct=3.0, peak=100.0 + max(net, 0),
                       guard_state=guard_state, counters={})
    ts_end = ts0 + 6 * 3600
    tl.finish_contest(1000.0, cash, "failed", ts=ts_end)
    rb1 = tl.read_back(BASE_SETTING)
    changed = {}
    for reg, p1 in rb1["profiles"].items():
        p0 = rb0["profiles"].get(reg) or {}
        if p0 != p1:
            changed[reg] = {
                "goal": [p0.get("goal"), p1.get("goal")],
                "mv": [((p0.get("params") or {}).get("mv")),
                       ((p1.get("params") or {}).get("mv"))],
                "size_frac": [p0.get("size_frac"), p1.get("size_frac")],
                "learner": [p0.get("learner"), p1.get("learner")],
            }
    return {
        "state_dir": str(d),
        "profiles_before": rb0["profiles"],
        "profiles_after": rb1["profiles"],
        "profiles_changed_after_closes": changed,
        "files": _state_files(d),
        "final_cash": round(cash, 4),
        "final_knobs": rb1["learner_state"].get("knobs"),
        "final_guard": rb1["survival_guard"],
        "final_mistake_memory": rb1["learner_state"].get("mistake_memory"),
        "final_combo": rb1["learner_state"].get("combo"),
    }


def _phase2(d: Path, start_new_contest: bool = True) -> dict:
    """Run 2 (fresh process): must start from run 1's persisted state."""
    _set_env(d)
    import twin_learners as tl
    rb0 = tl.read_back(BASE_SETTING)
    knobs0 = rb0["learner_state"].get("knobs")
    guard0 = rb0["survival_guard"]
    mm0 = rb0["learner_state"].get("mistake_memory")
    combo0 = rb0["learner_state"].get("combo")
    started = None
    rb1 = rb0
    if start_new_contest:
        ts = datetime(2026, 6, 2, 15, 0, tzinfo=timezone.utc).timestamp()
        tl.init_account(1000.0, 1000.0, now=datetime.fromtimestamp(ts, timezone.utc))
        rb1 = tl.read_back(BASE_SETTING)
        started = {
            "overwatch": rb1["learner_state"].get("overwatch"),
            "combo": rb1["learner_state"].get("combo"),
            "profiles_after_new_contest": {
                reg: {
                    "goal": p.get("goal"),
                    "size_frac": p.get("size_frac"),
                    "learner": p.get("learner"),
                } for reg, p in rb1["profiles"].items()
            },
        }
    return {
        "state_dir": str(d),
        "start_knobs": knobs0,
        "start_guard": guard0,
        "start_mistake_memory": mm0,
        "start_combo": combo0,
        "start_profiles": {
            reg: {
                "goal": p.get("goal"),
                "size_frac": p.get("size_frac"),
                "learner": p.get("learner"),
            } for reg, p in rb0["profiles"].items()
        },
        "started_new_contest": started,
        "files": _state_files(d),
    }


def _run_worker_day(d: Path, day: int, hours: int = 12) -> dict:
    """Real twin worker replay: profiles must move after its own closes."""
    _set_env(d)
    sys.path.insert(0, str(ROOT))
    import paper_twin_2026_12_29 as pt
    z, meta, specs, handles = pt._setup_shared()
    N0 = int(meta["N0"])
    E = int(meta["E"])
    pt._META_N0_GLOBAL[0] = N0
    cost_summary, half_by_coin = pt.load_cost_table()
    prehistory = {pt.CI[c]: meta["prehistory_hourly"].get(c, [])
                  for c in pt.COINS}
    lc = pt._live_consts("1k", half_by_coin)
    lc["N0"] = N0
    lc["E"] = E
    lc["exit_mode"] = "A"
    pt._worker_init(specs, meta["events_by_t"], meta["regime_by_g"],
                    prehistory, str(d), lc)
    initial = json.loads(json.dumps(pt._META["profiles"], default=str))
    res = pt.worker_check((int(day), int(hours), "1k"))
    final = json.loads(json.dumps(pt._META["profiles"], default=str))
    hist = list(pt._META.get("profile_history") or [])
    pt._close_shared(handles)
    changed_regimes = [r for r in final if initial.get(r) != final.get(r)]
    return {
        "day": int(day), "hours": int(hours),
        "ok": bool(res.get("ok")),
        "mismatch_count": res.get("mismatch_count"),
        "decisions_compared": res.get("decisions_compared"),
        "ref_entries": res.get("ref_entries"),
        "sim_entries": res.get("sim_entries"),
        "profile_updates": (res.get("sim_counters") or {}).get("profile_updates", 0),
        "profile_history_count": len(hist),
        "profile_history_sample": hist[:3],
        "initial_profiles": {
            r: {"goal": p.get("goal"), "size_frac": p.get("size_frac"),
                "learner": p.get("learner")}
            for r, p in initial.items()},
        "final_profiles": {
            r: {"goal": p.get("goal"), "size_frac": p.get("size_frac"),
                "learner": p.get("learner")}
            for r, p in final.items()},
        "changed_regimes": changed_regimes,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["run1", "run2"], default=None)
    ap.add_argument("--state-dir", default=None)
    ap.add_argument("--worker-day", type=int, default=None)
    ap.add_argument("--hours", type=int, default=12)
    ap.add_argument("--out", default=str(OUT_JSON))
    args = ap.parse_args()
    if args.phase:
        if not args.state_dir:
            raise SystemExit("--phase needs --state-dir")
        d = Path(args.state_dir)
        out = _phase1(d) if args.phase == "run1" else _phase2(d)
        print(json.dumps(out, default=str))
        return 0
    if args.worker_day is not None:
        if not args.state_dir:
            raise SystemExit("--worker-day needs --state-dir")
        print(json.dumps(_run_worker_day(Path(args.state_dir),
                                         args.worker_day, args.hours),
                         default=str))
        return 0

    tmp = Path(tempfile.mkdtemp(prefix="twin_learning_proof_"))
    run_dir = tmp / "run_state"
    live_empty = tmp / "live_empty"
    # Gap 1: a fresh run starts from the same state live starts from.
    _set_env(live_empty)
    sys.path.insert(0, str(ROOT))
    import market_regime as mr
    import live_learners as ll
    import twin_learners as tl
    live_state = ll.read_learner_state()
    live_profiles = ll.effective_regime_profiles(BASE_SETTING,
                                                phase="CONTEST",
                                                state=live_state)
    _set_env(run_dir)
    fresh = tl.read_back(BASE_SETTING)["profiles"]
    keys = ("goal", "stop", "hold", "size_frac", "size_frac_override",
            "params", "regime", "regime_profile", "regime_sit_out", "learner")
    diffs = []
    for reg in mr.REGIMES:
        for k in keys:
            if (live_profiles.get(reg) or {}).get(k) != (fresh.get(reg) or {}).get(k):
                diffs.append({"regime": reg, "key": k,
                              "live": (live_profiles.get(reg) or {}).get(k),
                              "twin": (fresh.get(reg) or {}).get(k)})
    fresh_matches_live = not diffs
    raw = {reg: mr.apply_regime_profile(BASE_SETTING, reg, phase="CONTEST")
           for reg in mr.REGIMES}
    raw_compare = {
        "goal_matches_raw": all(raw[r].get("goal") == fresh[r].get("goal")
                                for r in mr.REGIMES),
        "live_empty_size_mult": (live_state.get("overwatch") or {}).get("size_mult"),
        "live_empty_confidence":
            (live_state.get("overwatch") or {}).get("confidence_bias_points"),
        "raw_size_frac": {r: raw[r].get("size_frac") for r in mr.REGIMES},
        "fresh_size_frac": {r: fresh[r].get("size_frac") for r in mr.REGIMES},
        "note": "Live scanner applies its ON plate dials at entry even on an "
                "empty learner state; twin fresh matches that live baseline.",
    }

    # Gap 2: two separate processes, same per-run state folder.
    py = sys.executable
    p1 = subprocess.run(
        [py, str(Path(__file__).resolve()), "--phase", "run1",
         "--state-dir", str(run_dir)],
        cwd=str(ROOT), capture_output=True, text=True)
    if p1.returncode != 0:
        print(p1.stderr[-2000:], file=sys.stderr)
        return 3
    r1 = json.loads(p1.stdout)
    p2 = subprocess.run(
        [py, str(Path(__file__).resolve()), "--phase", "run2",
         "--state-dir", str(run_dir)],
        cwd=str(ROOT), capture_output=True, text=True)
    if p2.returncode != 0:
        print(p2.stderr[-2000:], file=sys.stderr)
        return 3
    r2 = json.loads(p2.stdout)
    run2_started_from_run1 = {
        "knobs_equal": r2.get("start_knobs") == r1.get("final_knobs"),
        "mistake_equal": r2.get("start_mistake_memory")
        == r1.get("final_mistake_memory"),
        "guard_present": bool(r2.get("start_guard")),
        "combo_present": bool(r2.get("start_combo")),
        "run2_knobs": r2.get("start_knobs"),
        "run2_combo": r2.get("start_combo"),
        "run2_guard_loss_streak": (r2.get("start_guard") or {}).get("loss_streak"),
        "run2_mistake": r2.get("start_mistake_memory"),
        "new_contest": r2.get("started_new_contest"),
    }
    doc = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gap1_fresh_run_matches_live_start": fresh_matches_live,
        "gap1_fresh_mismatches": diffs,
        "gap1_raw_baseline": raw_compare,
        "gap1_profiles_changed_after_closes": r1.get("profiles_changed_after_closes"),
        "gap1_profile_change_regimes": sorted(
            (r1.get("profiles_changed_after_closes") or {}).keys()),
        "gap2_run1_files": r1.get("files"),
        "gap2_run2_files": r2.get("files"),
        "gap2_run2_started_from_run1": run2_started_from_run1,
        "run1": {k: v for k, v in r1.items() if k not in (
            "profiles_before", "profiles_after")},
        "run2": r2,
    }
    Path(args.out).write_text(json.dumps(doc, indent=1, default=str) + "\n",
                              encoding="utf-8")
    print(json.dumps({
        "gap1_fresh_run_matches_live_start": fresh_matches_live,
        "gap1_raw_goal_matches": raw_compare["goal_matches_raw"],
        "gap1_live_empty_size_mult": raw_compare["live_empty_size_mult"],
        "gap1_profile_change_regimes":
            doc["gap1_profile_change_regimes"],
        "gap1_closes_changed_profile": bool(
            doc["gap1_profile_change_regimes"]),
        "gap2_run2_knobs_equal": run2_started_from_run1["knobs_equal"],
        "gap2_run2_mistake_equal": run2_started_from_run1["mistake_equal"],
        "gap2_run2_guard_present": run2_started_from_run1["guard_present"],
        "gap2_run2_combo_present": run2_started_from_run1["combo_present"],
        "output": str(args.out),
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
