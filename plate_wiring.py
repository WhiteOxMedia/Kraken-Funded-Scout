"""Plate-to-decision dials (work order 2026-12-20).

Every wired console plate control starts OFF behind its own dial, read live
each cycle.  Dial pattern (same as exit_extension.dial.json): env override
first, then a dial file beside the state (the repo root here), then the
default OFF.  Anything other than exactly "1" means OFF.  Rollback = delete
the dial file or set it to 0.  No restart needed.

Dials:
  gate_quality_wired   Gate quality -> weekly Overwatch gate thresholds
  payer_ratio_wired    Window payer ratio -> causal EWMA gate step
  burial_alpha_wired   Burial hindsight -> causal alpha multiplier
  stalled_exit_wired   Stayed-too-long -> racer stall exit tighten
  tide_state_wired     Tide history -> racer entry bar and size
  capture_ratio_wired  Learning plate median payer capture -> alpha fill scaling
  watchdog_lesson_wired  Watchdog playbook/lessons/win rate -> Overwatch entry + size
  setup_eta_wired        Setup ETA subset mean -> Overwatch entry + size
  rolling_eta_wired      Rolling ETA rate -> Overwatch entry + size
  weekly_projection_wired Weekly projection recent mean -> Overwatch entry + size
  mover_ledger_wired     Scout mover ledger net -> Overwatch entry + size
  popup_history_wired    Popup history sell share -> Overwatch entry + size
  suppression_strip_wired Suppression rate -> Overwatch entry bar
  buried_popups_wired    Buried popups money left -> Overwatch entry bar
  her_words_wired        Her words urgent share -> Overwatch entry + size
  light_panel_wired      Light panel silent watch count -> Overwatch entry + size
  bones_wired            Bones balance-ledger residual -> Overwatch entry + size
  cache_strip_wired      Plate cache hit rate -> Overwatch entry + size
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent

DIALS = (
    "gate_quality_wired",
    "payer_ratio_wired",
    "burial_alpha_wired",
    "stalled_exit_wired",
    "tide_state_wired",
    "capture_ratio_wired",
    "watchdog_lesson_wired",
    "setup_eta_wired",
    "rolling_eta_wired",
    "weekly_projection_wired",
    "mover_ledger_wired",
    "popup_history_wired",
    "suppression_strip_wired",
    "buried_popups_wired",
    "her_words_wired",
    "light_panel_wired",
    "bones_wired",
    "cache_strip_wired",
)


def dial_path(name: str) -> Path:
    explicit = os.environ.get(f"{name.upper()}_DIAL_FILE")
    if explicit:
        return Path(explicit)
    return ROOT / f"{name}.dial.json"


def dial_on(name: str) -> bool:
    """True only when the dial is exactly '1'; default OFF, read live."""
    if name not in DIALS:
        return False
    env = os.environ.get(name.upper())
    if env is not None:
        return str(env).strip() == "1"
    try:
        doc = json.loads(dial_path(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if isinstance(doc, dict):
        val = doc.get(name, doc.get("wired", ""))
    else:
        val = doc
    return str(val).strip() == "1"


def dial_states() -> dict:
    """Current state of every dial (for the console and reports)."""
    return {name: dial_on(name) for name in DIALS}
