"""THE EARNING SLICE — the part of the record that earns, as DATA.

The economics gate is right about the whole book (mean −$0.06 a close). It is
not right about every part of it. `earn_slice.json` is written by the study
(`diag_earnslices.py`), never typed by hand: it holds the conditions, the
close count, the win rate, the mean net after fees and the t value.

`match(entry_ctx)` answers one question for one entry: does this entry belong
to that slice? Nothing here loosens a rule on its own — `strategy_economics`
keeps its verdict over the whole book and only lets a MATCHING entry through.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

log = logging.getLogger(__name__)

FILE = Path(__file__).with_name("earn_slice.json")
MAX_AGE_DAYS = 14.0
MIN_N = 30
_LOGGED = {"day": None}


def load(path: Path | None = None) -> dict:
    try:
        doc = json.loads(Path(path or FILE).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def stale_days(path: Path | None = None):
    try:
        return (time.time() - Path(path or FILE).stat().st_mtime) / 86400.0
    except OSError:
        return None


def match(entry_ctx: dict | None, path: Path | None = None) -> dict | None:
    """The slice stats when this entry is in it, else None."""
    if not entry_ctx:
        return None
    doc = load(path)
    if doc.get("disabled"):
        # Dec 11: hour 15 failed its out-of-sample half (t 1.36, median $0.00).
        # A slice that only holds in the half it was chosen from is dropped.
        return None
    conds = doc.get("conditions") or {}
    n = int(doc.get("n") or 0)
    mean = float(doc.get("mean_net_usd") or 0.0)
    if not conds or n < int(doc.get("min_n") or MIN_N) or mean <= 0.0:
        return None
    age = stale_days(path)
    if age is not None and age > MAX_AGE_DAYS:
        day = time.strftime("%Y-%m-%d")
        if _LOGGED["day"] != day:
            _LOGGED["day"] = day
            log.info("EARNING SLICE STALE — the study is %.1f days old; no entry "
                     "is let through on it", age)
        return None
    for key, allowed in conds.items():
        val = entry_ctx.get(key)
        if val is None:
            return None
        if str(val) not in {str(a) for a in allowed}:
            return None
    return {"label": doc.get("label") or "the earning slice",
            "n": n, "win_pct": doc.get("win_pct"),
            "mean_net_usd": mean, "t": doc.get("t"),
            "conditions": conds}
