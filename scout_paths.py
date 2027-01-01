"""Shared path resolver for the shipped twin pack.

Environment variable first; the current Rainforest path stays as the fallback
when the variable is not set. No trading rule, size, exit, cost, or decision
logic lives here.
"""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT_SANDBOX_DIR = r"C:/Users/birds/Workspace/scout_sandbox"
DEFAULT_LIVE_DIR = r"C:/Users/birds/Workspace/kraken_scout"
DEFAULT_BACKFILL_DB = (
    r"C:/Users/birds/Workspace/Kraken-Funded-Scout/sandbox/"
    r"sandbox_contest_1m_backfill_2026_12_25.db"
)


def _resolve(env_name: str, default: str) -> Path:
    value = os.environ.get(env_name)
    return Path(value) if value else Path(default)


def sandbox_dir() -> Path:
    return _resolve("SCOUT_SANDBOX_DIR", DEFAULT_SANDBOX_DIR)


def live_dir() -> Path:
    value = os.environ.get("SCOUT_LIVE_DIR")
    if value:
        return Path(value)
    default = Path(DEFAULT_LIVE_DIR)
    if default.exists():
        return default
    here = Path(__file__).resolve().parent
    if here.exists():
        return here
    return default


def live_file(rel: str) -> Path:
    return live_dir() / rel


def backfill_db() -> Path:
    return _resolve("SCOUT_BACKFILL_DB", DEFAULT_BACKFILL_DB)
