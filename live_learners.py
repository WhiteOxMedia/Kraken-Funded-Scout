"""THE LIVE CLOSE-LEARNING FEED (Dec 31 2026).

Every live close — a racer close, a scanner GET OUT close, a console SOLD,
the rule71 paper runner and the twin — runs the SAME learners through this
one function, in the same order:

  1. survival_guard.record_close        (loss streak / drawdown pause)
  2. overwatch_optimizer.refresh         (micro-adjust + mistake memory)
  3. meta_layers.audit_close             (SAL after-close audit)
  4. knob_registry.log_trade             (per-trade knob log, before/after)

Every step fails soft: a broken learner must never break the money path.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import knob_registry as kr

LEARNERS = ("survival_guard", "overwatch_refresh_mistake_memory", "sal_audit")
_ROOT = Path(__file__).resolve().parent

# Sandbox safety: a test or runner that points the contest account at a temp
# folder (and does not set an explicit learner path) gets every learner state
# file inside THAT folder. A test can never write the live learner files.
_SANDBOX_FILES = {
    "SCOUT_OVERWATCH_STATE": "overwatch_state.json",
    "SCOUT_OVERWATCH_LEARNING": "overwatch_learning.json",
    "SCOUT_HINDSIGHT_LOG": "overwatch_hindsight.jsonl",
    "SCOUT_HINDSIGHT_CURSOR": "overwatch_hindsight_cursor.json",
    "SCOUT_PROFIT_GUARD_STATE": "profit_guard_state.json",
    "SCOUT_META_STATE": "meta_layers_state.json",
    "SCOUT_DISCIPLINE_STATE": "discipline_state.json",
    "SCOUT_DISCIPLINE_SUPPRESSIONS": "popup_suppressions.jsonl",
    "SCOUT_DISCIPLINE_VOICE": "voice_log.jsonl",
    "SCOUT_SURVIVAL_GUARD_STATE": "survival_guard_state.json",
    "SCOUT_GATE_LEARNING_STATE": "overwatch_gate_learning.json",
    "SCOUT_GATE_DECISIONS": "overwatch_gate_decisions.jsonl",
    "SCOUT_GATE_RULES": "overwatch_gate_rules.json",
    "SCOUT_CLIMB_RULES": "climb_rules.json",
    "SCOUT_GATE_TELEMETRY": "gate_telemetry.jsonl",
    "SCOUT_AUTO_ADJUST_DIR": "auto_adjust",
    "SCOUT_KNOB_LOG": "knob_log.jsonl",
    "SCOUT_COMBO_SCOREBOARD": "contest_combo_scoreboard.json",
    "SCOUT_LIVE_TRADES_FILE": "live_trades.jsonl",
    "SCOUT_POPUPS_FILE": "popups.jsonl",
}


def _sandbox_dir() -> Path | None:
    if os.environ.get("SCOUT_OVERWATCH_STATE"):
        return None  # explicitly isolated (twin, rule71, proof harness)
    acct = os.environ.get("SCOUT_CONTEST_ACCOUNT_FILE")
    if acct:
        p = Path(acct).resolve()
        if p.parent != _ROOT:
            return p.parent
    try:
        import contest_account as ca
        p = Path(ca.STATE_FILE).resolve()
        if p.parent != _ROOT:
            return p.parent
    except Exception:
        pass
    return None


def _redirect_sandbox(d: Path) -> None:
    os.environ.setdefault("SCOUT_CONTEST_ACCOUNT_FILE", str(d / "contest_account.json"))
    os.environ.setdefault("SCOUT_CONTEST_TRADES_FILE", str(d / "contest_trades.jsonl"))
    for env, name in _SANDBOX_FILES.items():
        os.environ.setdefault(env, str(d / name))
    for env in ("SCOUT_HINDSIGHT_NUMBER", "SCOUT_HINDSIGHT_STATE"):
        os.environ.setdefault(env, os.environ["SCOUT_CONTEST_ACCOUNT_FILE"]
                              if env == "SCOUT_HINDSIGHT_NUMBER"
                              else os.environ["SCOUT_OVERWATCH_STATE"])
    rebind = {
        "overwatch_optimizer": {"STATE_FILE": d / "overwatch_state.json"},
        "overwatch_learner": {"STATE_FILE": d / "overwatch_learning.json"},
        "meta_layers": {"STATE_FILE": d / "meta_layers_state.json"},
        "discipline": {
            "STATE_FILE": d / "discipline_state.json",
            "SUPPRESSION_FILE": d / "popup_suppressions.jsonl",
            "VOICE_FILE": d / "voice_log.jsonl"},
        "survival_guard": {"STATE_FILE": d / "survival_guard_state.json"},
        "overwatch_hindsight": {
            "LOG_PATH": d / "overwatch_hindsight.jsonl",
            "NUMBER_PATH": d / "contest_account.json",
            "STATE_PATH": d / "overwatch_state.json",
            "CURSOR_PATH": d / "overwatch_hindsight_cursor.json"},
        "overwatch_gate_learning": {
            "TELEMETRY_PATH": d / "gate_telemetry.jsonl",
            "OHLCV_PATH": d / "gate_ohlcv.jsonl",
            "STATE_PATH": d / "overwatch_gate_learning.json",
            "DECISIONS_PATH": d / "overwatch_gate_decisions.jsonl",
            "RULES_PATH": d / "overwatch_gate_rules.json",
            "CLIMB_RULES_PATH": d / "climb_rules.json",
            "CONSOLE_STATE_PATH": d / "console_state.json"},
        "auto_adjust": {"EVIDENCE_DIR": d / "auto_adjust"},
    }
    for mod_name, attrs in rebind.items():
        mod = sys.modules.get(mod_name)
        if mod is None:
            continue
        for attr, path in attrs.items():
            try:
                setattr(mod, attr, path)
            except Exception:
                pass


def _read_json(env: str, default_name: str) -> dict:
    from live_state_guard import resolve_path
    try:
        doc = json.loads(resolve_path(env, default_name).read_text(
            encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def read_learner_state() -> dict:
    """Read back every learner state file exactly as the live path reads it.

    Live already calls these readers at entry (background_scanner and
    racer_live); the twin calls this after every close so its per-regime
    profiles and guard start from the same persisted learner state.
    """
    import json as _json
    import os as _os
    from datetime import datetime, timezone
    ow = {
        "confidence_bias_points": 0.0, "goal_bias_pct": 0.0,
        "size_mult": 1.0, "state_present": False,
    }
    try:
        import overwatch_optimizer as _ow
        doc = _ow._load_prior()
        ow["confidence_bias_points"] = float(_ow.confidence_bias_points() or 0.0)
        ow["goal_bias_pct"] = float(_ow.goal_bias_pct() or 0.0)
        ow["size_mult"] = float(_ow.size_multiplier() or 1.0)
        ow["state_present"] = bool(isinstance(doc, dict) and doc)
        if isinstance(doc, dict):
            ow["updated_at"] = doc.get("updated_at")
            ow["combo"] = doc.get("combo")
    except Exception:
        pass
    mistake = {}
    try:
        import overwatch_learner as _ol
        doc = _ol._load()
        contexts = doc.get("contexts") if isinstance(doc, dict) else {}
        contexts = contexts if isinstance(contexts, dict) else {}
        mistake = {
            "updated_at": doc.get("updated_at") if isinstance(doc, dict) else None,
            "contexts_n": len(contexts),
            "deep_n": sum(1 for c in contexts.values()
                          if isinstance(c, dict) and c.get("deep")),
            "blocked_n": sum(1 for c in contexts.values()
                             if isinstance(c, dict) and c.get("entry_blocked")),
            "probation_n": sum(1 for c in contexts.values()
                               if isinstance(c, dict) and c.get("probation")),
            "last_mistake": doc.get("last_mistake") if isinstance(doc, dict) else None,
        }
    except Exception:
        pass
    guard = {}
    try:
        import survival_guard as _sg
        g = _sg.load_guard()
        guard = g.state
    except Exception:
        pass
    gate_rules = {}
    try:
        import wire_health as _wh
        gr = _wh.gate_rule_tune()
        if isinstance(gr, dict):
            gate_rules = {
                "ok": bool(gr.get("ok")),
                "bar_shift": float(gr.get("bar_shift") or 0.0),
                "applied": list(gr.get("applied") or []),
            }
    except Exception:
        pass
    combo = {}
    try:
        import contest_combos as _cc
        doc = _cc._read()
        contests = doc.get("contests") if isinstance(doc, dict) else []
        last = None
        for c in reversed(contests or []):
            if isinstance(c, dict) and c.get("result") != "superseded":
                last = c
                break
        combo = {
            "updated_at": doc.get("updated_at") if isinstance(doc, dict) else None,
            "contests_n": len(contests or []),
            "last_contest": last,
            "last_combo": (last or {}).get("combo"),
            "starting_knobs": (last or {}).get("starting_knobs"),
            "scoreboard": _cc.scoreboard_summary(),
        }
    except Exception:
        pass
    knobs = {}
    try:
        import knob_registry as _kr
        knobs = _kr.snapshot()
    except Exception:
        pass
    return {
        "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "overwatch": ow,
        "mistake_memory": mistake,
        "survival_guard": guard,
        "gate_rules": gate_rules,
        "combo": combo,
        "knobs": knobs,
    }


def effective_regime_profiles(setting: dict, phase: str = "CONTEST",
                              state: dict | None = None) -> dict:
    """Live regime profiles with the learner read-back applied in one place.

    This is the same profile the live scan path uses after
    market_regime.apply_regime_profile; the Overwatch goal/size/confidence
    knobs, gate-rule bar shift, mistake-memory summary and combo scoreboard
    are the same values live reads from its own files.
    """
    import copy
    import market_regime as mr
    st = state if isinstance(state, dict) else read_learner_state()
    ow = dict(st.get("overwatch") or {})
    combo = dict(st.get("combo") or {})
    # A combo scoreboard seeds the new contest's starting knobs when the
    # Overwatch state has not been written yet (contest_combos.on_new_contest).
    if not ow.get("state_present"):
        seed = combo.get("starting_knobs")
        if isinstance(seed, dict):
            ow["confidence_bias_points"] = float(
                seed.get("confidence_bias_points") or 0.0)
            ow["goal_bias_pct"] = float(seed.get("goal_bias_pct") or 0.0)
            ow["size_mult"] = float(seed.get("size_mult") or 1.0)
    goal_bias = float(ow.get("goal_bias_pct") or 0.0) / 100.0
    conf_bias = float(ow.get("confidence_bias_points") or 0.0)
    size_mult = float(ow.get("size_mult") or 1.0)
    gate_shift = float((st.get("gate_rules") or {}).get("bar_shift") or 0.0)
    mist = dict(st.get("mistake_memory") or {})
    out = {}
    for reg in mr.REGIMES:
        p = mr.apply_regime_profile(setting, reg, phase=phase)
        if p.get("goal") is not None:
            p["goal"] = max(0.0001, float(p["goal"]) + goal_bias)
        params = dict(p.get("params") or {})
        if params.get("mv") is not None and gate_shift:
            params["mv"] = max(0.0001, float(params["mv"]) *
                               (1.0 - 0.01 * gate_shift))
        p["params"] = params
        if p.get("size_frac") is not None:
            sf = max(0.0, float(p["size_frac"]) * size_mult)
            p["size_frac"] = sf
            p["size_frac_override"] = sf
        p["learner"] = {
            "confidence_bias_points": conf_bias,
            "goal_bias_pct": float(ow.get("goal_bias_pct") or 0.0),
            "size_mult": size_mult,
            "gate_bar_shift": gate_shift,
            "mistake_contexts": int(mist.get("contexts_n") or 0),
            "mistake_deep": int(mist.get("deep_n") or 0),
            "mistake_blocked": int(mist.get("blocked_n") or 0),
            "mistake_probation": int(mist.get("probation_n") or 0),
            "combo": combo.get("last_combo"),
            "combo_starting_knobs": copy.deepcopy(combo.get("starting_knobs")),
            "state_present": bool(ow.get("state_present")),
        }
        out[reg] = p
    return out


def after_close(*, trade_id: str, pair: str, net, balance, applied: bool,
                row: dict | None = None, watch: dict | None = None,
                source: str = "live", contest_size=None, now=None,
                guard_cb=None, before: dict | None = None,
                rows=None, refresh_state=None, log: bool = True,
                knob_log_path=None) -> dict:
    """Run every live learner for one close and log the knob move."""
    try:
        _sb = _sandbox_dir()
        if _sb is not None:
            _redirect_sandbox(_sb)
    except Exception:
        pass
    before = dict(before) if before is not None else kr.snapshot()
    stages = []
    cur = before

    # 1) the survivability guard (in-memory callback for the twin)
    if applied and net is not None:
        try:
            if guard_cb is not None:
                guard_cb()
            else:
                import survival_guard as sg
                size = contest_size
                if size is None:
                    try:
                        import contest_account as ca
                        size = float((ca.load_state() or {}).get("contest_size") or 0.0)
                    except Exception:
                        size = 0.0
                sg.record_close(float(net), float(balance), size, now=now)
        except Exception:
            pass
        nxt = kr.snapshot()
        stages.append((LEARNERS[0], cur, nxt))
        cur = nxt

    # 2) Overwatch refresh: micro-adjust AND the mistake memory (learner)
    try:
        import overwatch_optimizer as ow
        kwargs = {}
        if rows is not None:
            kwargs["rows"] = rows
        if now is not None:
            kwargs["now"] = now
        if refresh_state is not None:
            kwargs["state"] = refresh_state
        ow.refresh(**kwargs)
    except Exception:
        pass
    nxt = kr.snapshot()
    stages.append((LEARNERS[1], cur, nxt))
    cur = nxt

    # 3) the SAL after-close audit
    try:
        import meta_layers as ml
        kwargs = {}
        if now is not None:
            kwargs["when"] = now
        ml.audit_close(dict(row or {}), dict(watch or {}), **kwargs)
    except Exception:
        pass
    nxt = kr.snapshot()
    stages.append((LEARNERS[2], cur, nxt))
    cur = nxt

    # 4) the per-trade knob log
    if log:
        kr.log_trade(
            trade_id,
            {"net": net, "balance": balance, "applied": bool(applied),
             "pair": pair},
            before, cur, stages=stages, source=source,
            path=knob_log_path)
    readout = {}
    try:
        readout = read_learner_state()
    except Exception:
        readout = {}
    return {"before": before, "after": cur, "stages": stages,
            "learner_state": readout}
