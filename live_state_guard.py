"""LIVE STATE GUARD (Dec 31 2026).

One rule: a test or sandbox process never reads or writes the live
learner / guard / rules6 state files. The live processes keep the live
paths unchanged.

Resolution order for a state file:
  1. the module's own env override (twin, rule71, explicit tests)
  2. an explicit path the caller pinned (test patches the module global)
  3. a sandbox directory detected from the process:
       - SCOUT_RUNTIME_DIR pointing outside the repo root
       - SCOUT_CONTEST_ACCOUNT_FILE pointing outside the repo root
       - contest_account.STATE_FILE pointing outside the repo root
       - a test process (argv0 test_*.py / pytest) -> private temp dir
  4. the live file in the repo root.

The live scanner, racer, console and twin workers never match step 3,
so their defaults are exactly as before.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_TEST_DIR: Path | None = None


def _is_test_process() -> bool:
    try:
        name = os.path.basename(sys.argv[0] or "").lower()
    except Exception:
        name = ""
    if name.startswith("test_") or name.startswith("pytest"):
        return True
    if "pytest" in sys.modules:
        return True
    return False


_SANDBOX_ENVS = (
    "SCOUT_OVERWATCH_STATE", "SCOUT_OVERWATCH_LEARNING",
    "SCOUT_PROFIT_GUARD_STATE", "SCOUT_META_STATE",
    "SCOUT_DISCIPLINE_STATE", "SCOUT_SURVIVAL_GUARD_STATE",
    "SCOUT_KNOB_LOG", "SCOUT_LIVE_TRADES_FILE",
    "SCOUT_RULES6_STATE", "SCOUT_RULES6_JOURNAL",
    "SCOUT_HINDSIGHT_LOG", "SCOUT_HINDSIGHT_CURSOR",
    "SCOUT_HINDSIGHT_STATE", "SCOUT_GATE_LEARNING_STATE",
    "SCOUT_GATE_RULES", "SCOUT_AUTO_ADJUST_DIR",
    "SCOUT_COMBO_SCOREBOARD",
)


def sandbox_dir() -> Path | None:
    """Return the sandbox directory for this process, or None for live."""
    cand: Path | None = None
    envr = os.environ.get("SCOUT_RUNTIME_DIR")
    if envr:
        try:
            p = Path(envr).resolve()
            if p != ROOT:
                cand = p
        except Exception:
            pass
    acct = os.environ.get("SCOUT_CONTEST_ACCOUNT_FILE")
    if acct:
        try:
            p = Path(acct).resolve()
            if p.parent != ROOT:
                cand = p.parent
        except Exception:
            pass
    # Any explicit learner state env outside the repo root also marks a
    # sandbox (twin, rule71, proof harness, test redirect); modules whose
    # own env is unset then resolve inside the SAME folder, never live.
    for envn in _SANDBOX_ENVS:
        val = os.environ.get(envn)
        if not val:
            continue
        try:
            p = Path(val).resolve()
            base = p.parent if p.suffix else p
            if base != ROOT:
                cand = cand or base
        except Exception:
            pass
    try:
        import contest_account as ca
        p = Path(str(getattr(ca, "STATE_FILE", ""))).resolve()
        if p.parent != ROOT:
            cand = p.parent
    except Exception:
        pass
    if cand is not None:
        try:
            cand.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        return cand
    if _is_test_process():
        global _TEST_DIR
        if _TEST_DIR is None:
            _TEST_DIR = Path(tempfile.gettempdir()) / f"scout_test_sandbox_{os.getpid()}"
            _TEST_DIR.mkdir(parents=True, exist_ok=True)
        return _TEST_DIR
    return None


def resolve_path(env_name: str, default_name: str, explicit=None) -> Path:
    """Resolve one state file with the guard order above."""
    value = os.environ.get(env_name)
    if value:
        return Path(value)
    live = ROOT / default_name
    if explicit is not None:
        try:
            ep = Path(explicit)
            if ep.resolve() != live.resolve():
                return ep
        except Exception:
            pass
    sb = sandbox_dir()
    if sb is not None:
        return sb / default_name
    return live
