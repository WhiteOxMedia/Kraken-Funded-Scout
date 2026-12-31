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
    return {"before": before, "after": cur, "stages": stages}
