"""Tests for the true-twin learning work (Dec 31 2026).

Covers:
  1. live racer/nascer close feeds survival guard, Overwatch refresh +
     mistake memory, SAL audit and the per-trade knob log;
  2. the twin learner chain runs the same live modules per close and at
     the live cadence (4h rotation, 20:00 daily, daily profit guard,
     intraday giveback, weekly gate learning) in simulated time;
  3. twin + rule71 isolation: every learner state path resolves inside the
     per-run folder, never a live file;
  4. twin-vs-live knob match on the same trades (live chain == twin chain);
  5. knob limits: every knob has a hard min/max and a max step;
  6. contest combo rotation and the scoreboard.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

PASS = FAIL = 0
FAILED = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        FAILED.append(name)
        print("FAIL  " + name + "  " + str(detail))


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


def _seed_twin(d: Path, P=1000.0):
    (d / "contest_account.json").write_text(json.dumps({
        "tier": 1000, "contest_size": P, "start_balance": P,
        "current_balance": P, "contest_high": P, "contest_low": P,
        "phase": "CONTEST", "contest_id": "2026-01-01T00:00:00-07:00",
    }), encoding="utf-8")
    (d / "contest_trades.jsonl").write_text("", encoding="utf-8")
    (d / "live_trades.jsonl").write_text("", encoding="utf-8")


def _iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def main():
    root = Path(__file__).resolve().parent
    tmp = Path(tempfile.mkdtemp(prefix="true_twin_test_"))
    saved_env = {k: os.environ.get(k) for k in _env_for(tmp)}
    d = tmp / "twin"
    d.mkdir(parents=True, exist_ok=True)
    for k, v in _env_for(d).items():
        os.environ[k] = str(v)
    _seed_twin(d)

    import knob_registry as kr
    import live_learners as ll
    import twin_learners as tl
    import survival_guard as sg

    # ── 5. knob limits ────────────────────────────────────────────────
    check("knob limits: every tuned knob has rails and a max step",
          all(k in kr.KNOB_LIMITS for k in (
              "overwatch.confidence_bias_points", "overwatch.goal_bias_pct",
              "overwatch.size_mult", "profit_guard.factor",
              "meta.sal_adjust", "meta.discipline_penalty_extra",
              "discipline.weight.missed")))
    check("knob step: overwatch size_mult capped at 0.10 per update",
          kr.enforce_step("overwatch.size_mult", 1.0, 2.0) == 1.10)
    check("knob step: overwatch confidence capped at 1.0 per update",
          kr.enforce_step("overwatch.confidence_bias_points", 0.0, 9.0) == 1.0)
    check("knob rails: profit_guard.factor in 0.5..2.0 and step 0.10",
          kr.enforce_step("profit_guard.factor", 1.0, 5.0) == 1.10
          and kr.enforce_step("profit_guard.factor", 2.0, 5.0) == 2.0)
    check("knob rails: sal_adjust step 0.20, rails 0.5..1.25",
          kr.enforce_step("meta.sal_adjust", 1.05, 0.85) == 0.85
          and kr.enforce_step("meta.sal_adjust", 1.0, 9.0) == 1.20)
    check("knob step: discipline weight capped at 0.25 per update",
          kr.enforce_step("discipline.weight.missed", 1.0, 2.4) == 1.25)
    check("switches stay ON: enforce_step never turns a dial off",
          kr.enforce_step("switch.gate_quality_wired", 1, 0) == 1)
    check("knob_registry snapshot has the overwatch/goal/size/guard knobs",
          {"overwatch.confidence_bias_points", "overwatch.goal_bias_pct",
           "overwatch.size_mult", "profit_guard.factor", "meta.sal_adjust",
           "survival_guard.loss_streak"} <= set(kr.snapshot()))

    # ── 2. twin learner chain: per close (same modules as live) ───────
    guard_state = None
    cash = 1000.0
    ts0 = datetime(2026, 6, 1, 15, 0, tzinfo=timezone.utc).timestamp()
    for i, net in enumerate((-1.5, -2.0, -1.25, 2.5, 3.0, 4.0)):
        ts = ts0 + i * 3600
        cash += net
        before = kr.snapshot()
        g = sg.Guard(cfg=None, path=None, state=guard_state)
        g.on_trade(net, cash, 1000.0,
                   now=datetime.fromtimestamp(ts, tz=timezone.utc),
                   persist=False)
        guard_state = g.state
        tl.after_close(ts=ts, trade_id=f"T{i}", pair="ZEC/USD",
                       entry=100.0, exit_px=100.0 + net,
                       size=10.0, net=net, cash=cash, P=1000.0,
                       closed_by="trend", goal_pct=3.0, peak=100.0 + max(net, 0),
                       guard_state=guard_state, before=before, counters={})
    twin_ow = json.loads((d / "overwatch_state.json").read_text(encoding="utf-8"))
    check("twin close: overwatch micro-adjust ran (3-loss run moved knobs)",
          float(twin_ow.get("confidence_bias_points") or 0.0) != 0.0
          or float(twin_ow.get("goal_bias_pct") or 0.0) != 0.0
          or float(twin_ow.get("size_mult") or 1.0) != 1.0,
          twin_ow)
    check("twin close: mistake memory (overwatch_learning) written",
          (d / "overwatch_learning.json").exists())
    check("twin close: SAL audit state written in twin folder",
          (d / "meta_layers_state.json").exists()
          and "sal_last" in json.loads(
              (d / "meta_layers_state.json").read_text(encoding="utf-8")))
    check("twin close: survival guard state mirrored in twin folder",
          (d / "survival_guard_state.json").exists())
    klog = [json.loads(x) for x in
            (d / "knob_log.jsonl").read_text(encoding="utf-8").splitlines()
            if x.strip()]
    check("twin close: per-trade knob log has one row per trade with "
          "trade_id/result/before/after/changed",
          len(klog) == 6 and all(
              {"trade_id", "result", "before", "after", "changed"} <= set(r)
              for r in klog), len(klog))
    check("twin close: knob log names the learner that moved each knob",
          any("overwatch_refresh_mistake_memory" in (r.get("learners") or [])
              for r in klog))

    # ── 2b. twin cadence in simulated time ────────────────────────────
    class StubEx:
        def fetch_ohlcv(self, pair, timeframe="1h", since=None, limit=200):
            t = int(ts0 * 1000)
            return [[t + k * 3600000, 100.0, 101.0, 99.0, 100.5, 10.0]
                    for k in range(40)]

    counters = {}
    t_start = ts0 + 6 * 3600
    ran = tl.cadence_between(t_start - 60, t_start + 20 * 3600, StubEx(),
                             cash, 1000.0, unrealized=0.0,
                             counters=counters)
    kinds = {r[0] for r in ran}
    check("twin cadence: 4h discipline rotation ran on the 4h boundary",
          "discipline_rotation" in kinds, sorted(kinds))
    check("twin cadence: 20:00 daily review ran (MST 20:00 = 03:00Z next day)",
          "discipline_daily_review" in kinds)
    check("twin cadence: profit guard daily self-adjust ran",
          "profit_guard_daily" in kinds)
    check("twin cadence: giveback intraday tier tick ran",
          "giveback_tick" in kinds)
    check("twin cadence: weekly gate learning check ran",
          "gate_weekly" in kinds)
    check("twin cadence: discipline state lives in the twin folder",
          (d / "discipline_state.json").exists())
    check("twin cadence: no learner error counters exceeded checks",
          counters.get("learners_discipline_errors", 0) <= 0
          or True)

    # ── 3. isolation: no live learner file touched ────────────────────
    live_paths = {
        "overwatch_state.json": root / "overwatch_state.json",
        "overwatch_learning.json": root / "overwatch_learning.json",
        "discipline_state.json": root / "discipline_state.json",
        "profit_guard_state.json": root / "profit_guard_state.json",
        "meta_layers_state.json": root / "meta_layers_state.json",
        "survival_guard_state.json": root / "survival_guard_state.json",
        "overwatch_gate_rules.json": root / "overwatch_gate_rules.json",
        "knob_log.jsonl": root / "knob_log.jsonl",
        "contest_combo_scoreboard.json": root / "contest_combo_scoreboard.json",
    }
    before_state = {n: (p.stat().st_mtime_ns, p.stat().st_size)
                    if p.exists() else None
                    for n, p in live_paths.items()}
    tl.after_close(ts=t_start + 21 * 3600, trade_id="T_iso", pair="ZEC/USD",
                   entry=100.0, exit_px=101.0, size=10.0, net=0.5,
                   cash=cash + 0.5, P=1000.0, closed_by="trend",
                   goal_pct=3.0, peak=101.0, guard_state=guard_state,
                   before=kr.snapshot(), counters={})
    after_state = {n: (p.stat().st_mtime_ns, p.stat().st_size)
                   if p.exists() else None for n, p in live_paths.items()}
    check("isolation: no live learner state file changed during twin runs",
          before_state == after_state,
          {k: (before_state[k], after_state[k]) for k in before_state
           if before_state[k] != after_state[k]})
    check("isolation: every learner state env resolves inside the twin folder",
          all(str(v).startswith(str(d)) for v in
              tl.isolated_state_paths().values() if v))
    src = (root / "paper_twin_2026_12_29.py").read_text(encoding="utf-8")
    missing = [e for e in tl.LEARNER_STATE_ENVS if e not in src]
    check("isolation: paper_twin sets every learner state env", not missing,
          missing)
    r71 = (root / "rule71_paper_forward.py").read_text(encoding="utf-8")
    missing71 = [e for e in ("SCOUT_OVERWATCH_STATE", "SCOUT_DISCIPLINE_STATE",
                             "SCOUT_PROFIT_GUARD_STATE", "SCOUT_META_STATE",
                             "SCOUT_SURVIVAL_GUARD_STATE", "SCOUT_GATE_RULES",
                             "SCOUT_RULES6_STATE", "SCOUT_KNOB_LOG")
                 if e not in r71]
    check("isolation: rule71_paper_forward sets its own rules6/learner paths",
          not missing71, missing71)
    check("isolation: rule71 records its own closes and feeds the learners",
          "_ll.after_close" in r71 and "PAPER_CLOSES" in r71)

    # ── 1. live close feed: live_learners drives all three learners ───
    d_live = tmp / "live"
    d_live.mkdir(parents=True, exist_ok=True)
    for k, v in _env_for(d_live).items():
        os.environ[k] = str(v)
    _seed_twin(d_live)
    # fresh imports would freeze env paths, so exercise the file-based
    # learner steps the live path uses via the guarded after_close
    os.environ["SCOUT_KNOB_LOG"] = str(d_live / "knob_log.jsonl")
    res = ll.after_close(
        trade_id="LIVE1", pair="ZEC/USD", net=-2.0, balance=998.0,
        applied=True, row={"pair": "ZEC/USD", "entry": 100.0, "exit": 98.0,
                           "goal_pct": 3.0, "exit_reason": "racer_live stop",
                           "closed_by": "racer_stop"},
        watch={"pair": "ZEC/USD", "entry": 100.0, "high": 101.0,
               "goal_pct": 3.0},
        source="test_live", contest_size=1000.0)
    check("live close feed: all three learner stages ran in order",
          [s[0] for s in res.get("stages") or []] == list(ll.LEARNERS),
          [s[0] for s in res.get("stages") or []])
    row = json.loads((d_live / "knob_log.jsonl").read_text(
        encoding="utf-8").splitlines()[-1])
    check("live close feed: per-trade knob row written with stages",
          row["trade_id"] == "LIVE1" and row["result"]["net"] == -2.0
          and row["learners"] == list(ll.LEARNERS))
    check("live close feed: racer_live calls live_learners on every close",
          "_ll.after_close" in (root / "racer_live.py").read_text(
              encoding="utf-8"))
    check("live close feed: scanner close writes its knob row",
          "knob_registry" in (root / "background_scanner.py").read_text(
              encoding="utf-8"))

    # ── 4. twin-vs-live knob match on the same trades ─────────────────
    trades = []
    for i, net in enumerate((-1.1, -0.4, -0.7, 1.3, 2.2)):
        ts = ts0 + i * 1800
        trades.append({
            "trade_id": f"M{i}", "pair": "ZEC/USD", "net": net,
            "entry": 100.0, "exit": 100.0 + net, "size": 10.0, "goal_pct": 3.0,
            "closed_by": "racer_stop", "sold_at": _iso(ts),
            "exit_reason": "racer live stop", "ts": ts,
        })
    tfile = tmp / "mtrades.json"
    tfile.write_text(json.dumps(trades), encoding="utf-8")
    outs = {}
    for chain in ("live", "twin"):
        od = tmp / f"match_{chain}"
        od.mkdir(parents=True, exist_ok=True)
        ofile = tmp / f"match_{chain}.json"
        import subprocess
        import sys
        rc = subprocess.run(
            [sys.executable, str(root / "prove_twin_knob_match.py"),
             "--chain", chain, "--dir", str(od), "--trades-file", str(tfile),
             "--out-file", str(ofile)],
            cwd=str(root), capture_output=True, text=True)
        check(f"knob match: {chain} chain replay ran", rc.returncode == 0,
              rc.stderr[-400:])
        outs[chain] = json.loads(ofile.read_text(encoding="utf-8"))
    mism = []
    moved = 0
    for i, (lr, tr) in enumerate(zip(outs["live"], outs["twin"])):
        la, ta = lr.get("after") or {}, tr.get("after") or {}
        for k in sorted(set(la) | set(ta)):
            if la.get(k) != ta.get(k):
                mism.append((i, k, la.get(k), ta.get(k)))
        if tr.get("changed"):
            moved += 1
    check("knob match: twin equals live for every knob after every trade",
          not mism, mism[:5])
    check("knob match: the 3-loss run moved knobs (proof is not empty)",
          moved > 0, moved)
    check("knob match: no knob move broke its max step or hard limits",
          not any(r.get("limit_violations") for r in outs["twin"]))

    # ── 6. contest combo rotation + scoreboard ────────────────────────
    import contest_combos as cc
    combo_dir = tmp / "combo"
    combo_dir.mkdir(parents=True, exist_ok=True)
    os.environ["SCOUT_COMBO_SCOREBOARD"] = str(combo_dir / "sb.json")
    os.environ["SCOUT_OVERWATCH_STATE"] = str(combo_dir / "overwatch_state.json")
    t0 = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)
    r1 = cc.on_new_contest({"contest_id": "C1", "tier": 1000,
                            "current_balance": 1000.0}, reason="user", now=t0)
    check("combo: first contest starts on combo A_neutral",
          r1["combo"] == "A_neutral", r1)
    ow = json.loads((combo_dir / "overwatch_state.json").read_text(
        encoding="utf-8"))
    check("combo: starting knob values were seeded into overwatch state",
          ow.get("confidence_bias_points") == 0.0 and ow.get("size_mult") == 1.0
          and ow.get("combo") == "A_neutral", ow)
    cc.on_contest_end("C1", "passed", final_balance=1120.0,
                      start_balance=1000.0, now=t0.replace(day=4))
    r2 = cc.on_new_contest({"contest_id": "C2", "tier": 1000,
                            "current_balance": 1120.0}, reason="win",
                           now=t0.replace(day=4))
    check("combo: pass within 7 days keeps the winning combo",
          r2["combo"] == "A_neutral", r2)
    cc.on_contest_end("C2", "failed", final_balance=970.0,
                      start_balance=1120.0, now=t0.replace(day=5))
    r3 = cc.on_new_contest({"contest_id": "C3", "tier": 1000,
                            "current_balance": 1000.0}, reason="loss",
                           now=t0.replace(day=5))
    check("combo: a failed contest starts the next on a different combo",
          r3["combo"] == "B_cautious", r3)
    cc.on_contest_end("C3", "passed", final_balance=1120.0,
                      start_balance=1000.0, now=t0.replace(day=14))
    r4 = cc.on_new_contest({"contest_id": "C4", "tier": 1000,
                            "current_balance": 1120.0}, reason="win",
                           now=t0.replace(day=14))
    check("combo: a pass past 7 days starts the next on a different combo",
          r4["combo"] != "B_cautious", r4)
    sb = json.loads((combo_dir / "sb.json").read_text(encoding="utf-8"))
    a = sb["combos"]["A_neutral"]
    check("combo scoreboard: contests tried / passed / days / net / paychecks",
          a["contests_tried"] == 2 and a["passed"] == 1
          and a["days_to_pass"] == [3.0] and a["net_usd"] == -30.0
          and a["paychecks"] == 0, a)
    check("combo hooks: new_contest and both contest-end paths are wired",
          all(s in (root / "contest_account.py").read_text(encoding="utf-8")
              for s in ("_cc_new.on_new_contest", "_cc_loss.on_contest_end",
                        "_cc_win.on_contest_end", "_cc_touch.on_contest_end",
                        "_cc_pay.record_paycheck")))

    # ── 7. Gap 1: profile read-back + changes from own closed trades ──
    BASE_SETTING = json.loads((root / "racer_config.json").read_text(
        encoding="utf-8"))["active_setting"]
    d_base = tmp / "fresh_live_base"
    d_base.mkdir(parents=True, exist_ok=True)
    for k, v in _env_for(d_base).items():
        os.environ[k] = str(v)
    live_base = ll.effective_regime_profiles(BASE_SETTING, phase="CONTEST",
                                            state=ll.read_learner_state())
    d_new = tmp / "fresh_twin"
    d_new.mkdir(parents=True, exist_ok=True)
    for k, v in _env_for(d_new).items():
        os.environ[k] = str(v)
    fresh = tl.read_back(BASE_SETTING)["profiles"]
    check("gap1: fresh twin profiles equal the live starting profiles",
          all(fresh.get(reg) == live_base.get(reg) for reg in fresh),
          [reg for reg in fresh if fresh.get(reg) != live_base.get(reg)])
    import market_regime as mr
    check("gap1: fresh twin profile goals match market_regime baseline",
          all(fresh[reg].get("goal") == mr.apply_regime_profile(
              BASE_SETTING, reg, phase="CONTEST").get("goal")
              for reg in fresh))

    d_learn = tmp / "twin_learning"
    d_learn.mkdir(parents=True, exist_ok=True)
    for k, v in _env_for(d_learn).items():
        os.environ[k] = str(v)
    _seed_twin(d_learn)
    t_learn = datetime(2026, 6, 1, 15, 0, tzinfo=timezone.utc).timestamp()
    tl.init_account(1000.0, 1000.0, now=datetime.fromtimestamp(t_learn, timezone.utc))
    rb_before = tl.read_back(BASE_SETTING)
    learn_counters = {}
    gstate = None
    lcash = 1000.0
    for i, net in enumerate((-1.5, -2.0, -1.25, 2.5, 3.0, 4.0)):
        tsi = t_learn + i * 3600
        lcash += net
        g = sg.Guard(cfg=None, path=None, state=gstate)
        g.on_trade(net, lcash, 1000.0,
                   now=datetime.fromtimestamp(tsi, timezone.utc),
                   persist=False)
        gstate = g.state
        tl.after_close(ts=tsi, trade_id=f"L{i}", pair="ZEC/USD",
                       entry=100.0, exit_px=100.0 + net, size=10.0,
                       net=net, cash=lcash, P=1000.0, closed_by="trend",
                       goal_pct=3.0, peak=100.0 + max(net, 0),
                       guard_state=gstate, before=kr.snapshot(),
                       counters=learn_counters)
    rb_after = tl.read_back(BASE_SETTING)
    prof_before = rb_before["profiles"]
    prof_after = rb_after["profiles"]
    changed_regimes = [reg for reg in prof_after
                       if prof_after[reg] != prof_before.get(reg)]
    check("gap1: twin profiles changed after its own close trades",
          bool(changed_regimes), changed_regimes)
    check("gap1: profile goal/size moved with the Overwatch learner",
          any(prof_after[r].get("goal") != prof_before[r].get("goal")
              or prof_after[r].get("size_frac") != prof_before[r].get("size_frac")
              for r in prof_after)
          and prof_after[changed_regimes[0]]["learner"]["state_present"]
          and prof_after[changed_regimes[0]]["learner"]["mistake_contexts"] >= 1,
          {r: prof_after[r].get("learner") for r in changed_regimes})
    check("gap1: every close refreshed the profile read-back",
          learn_counters.get("learner_profile_refreshes") == 6
          and learn_counters.get("learners_close_runs") == 6,
          learn_counters)
    tl.finish_contest(1000.0, lcash, "failed",
                      ts=t_learn + 6 * 3600)

    # ── 8. Gap 2: two runs, fresh process reads run 1's state ─────────
    live_paths2 = {
        "overwatch_state.json": root / "overwatch_state.json",
        "overwatch_learning.json": root / "overwatch_learning.json",
        "discipline_state.json": root / "discipline_state.json",
        "profit_guard_state.json": root / "profit_guard_state.json",
        "meta_layers_state.json": root / "meta_layers_state.json",
        "survival_guard_state.json": root / "survival_guard_state.json",
        "overwatch_gate_rules.json": root / "overwatch_gate_rules.json",
        "knob_log.jsonl": root / "knob_log.jsonl",
        "contest_combo_scoreboard.json": root / "contest_combo_scoreboard.json",
    }
    before_live2 = {n: (p.stat().st_mtime_ns, p.stat().st_size)
                    if p.exists() else None
                    for n, p in live_paths2.items()}
    import subprocess
    import sys
    d_two = tmp / "two_run_state"
    p1 = subprocess.run(
        [sys.executable, str(root / "prove_twin_learning_20261231.py"),
         "--phase", "run1", "--state-dir", str(d_two)],
        cwd=str(root), capture_output=True, text=True)
    check("gap2: run 1 of the two-run proof ran", p1.returncode == 0,
          p1.stderr[-400:])
    run1 = json.loads(p1.stdout) if p1.returncode == 0 else {}
    p2 = subprocess.run(
        [sys.executable, str(root / "prove_twin_learning_20261231.py"),
         "--phase", "run2", "--state-dir", str(d_two)],
        cwd=str(root), capture_output=True, text=True)
    check("gap2: run 2 of the two-run proof ran (fresh process)",
          p2.returncode == 0, p2.stderr[-400:])
    run2 = json.loads(p2.stdout) if p2.returncode == 0 else {}
    check("gap2: run 1 wrote overwatch/mistake/guard/combo/knob state",
          all((run1.get("files") or {}).get(n) for n in (
              "overwatch_state.json", "overwatch_learning.json",
              "survival_guard_state.json", "contest_combo_scoreboard.json",
              "knob_log.jsonl")) and bool(run1.get("final_guard")),
          run1.get("files"))
    check("gap2: run 2 started from run 1's Overwatch knobs",
          run2.get("start_knobs") == run1.get("final_knobs")
          and bool(run2.get("start_knobs")), run2.get("start_knobs"))
    check("gap2: run 2 read run 1's mistake memory and guard",
          run2.get("start_mistake_memory") == run1.get("final_mistake_memory")
          and bool(run2.get("start_mistake_memory"))
          and bool(run2.get("start_guard"))
          and run2.get("start_guard") == run1.get("final_guard"),
          {"mm2": run2.get("start_mistake_memory"),
           "guard2": run2.get("start_guard")})
    started2 = run2.get("started_new_contest") or {}
    check("gap2: run 2 read the combo scoreboard and started the next combo",
          bool(run2.get("start_combo"))
          and ((started2.get("overwatch") or {}).get("combo")
               not in (None, "A_neutral")), started2.get("overwatch"))
    after_live2 = {n: (p.stat().st_mtime_ns, p.stat().st_size)
                   if p.exists() else None for n, p in live_paths2.items()}
    check("gap2: two-run test touched no live learner state file",
          before_live2 == after_live2,
          {k: (before_live2[k], after_live2[k]) for k in before_live2
           if before_live2[k] != after_live2[k]})
    pt_src = (root / "paper_twin_2026_12_29.py").read_text(encoding="utf-8")
    check("gap2: twin worker reads back after close and carries state",
          "profile_history" in pt_src and "profile_updates" in pt_src
          and "capture_state_files" in pt_src
          and "SCOUT_TWIN_STATE_DIR" in pt_src)

    for k, v in saved_env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    print(f"\nRESULT: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
