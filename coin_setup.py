"""Per-coin best tested setup from the prediction matrix.

The matrix holds many model entries per coin.  The per-coin results added by
the sandbox sweeps (status ``edge_only_note``) carry the tested contest
numbers for each coin: passes, starts, median days, net dollars, and the
setup breakdown.  The Goal watch and the Trend watch read this module so each
coin's goal and trend use its own best tested setup (best entry, best exit,
pass rate, median days) instead of ignoring the notes.

A coin with no tested setup returns None: the Goal watch keeps its existing
keeper fallback (active model goal, then the rotation engine goal) and the
Trend watch keeps its candle-only read.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS_FILE = ((ROOT.parent / "scout_sandbox" / "coin_prediction_models.json")
               if (ROOT.parent / "scout_sandbox" / "coin_prediction_models.json").is_file()
               else ROOT / "sandbox" / "coin_prediction_models.json")
WHOLE_YEAR_STARTS = 72
_CACHE = {"key": None, "coins": {}}

_GOAL_RE = re.compile(r"\bgoal\s*\+?\s*([0-9]+(?:\.[0-9]+)?)\s*%", re.I)
_TARGET_RE = re.compile(r"\btarget\s*\+?\s*([0-9]+(?:\.[0-9]+)?)\s*%", re.I)
_STOP_RE = re.compile(r"\bstop\s*(?:-|under\s+)?\s*([0-9]+(?:\.[0-9]+)?)\s*%",
                      re.I)
_HOLD_RE = re.compile(
    r"\bhold\s*(?:cap\s*)?([0-9]+)\s*(?:one-minute\s+)?(?:bars|minutes|min)?",
    re.I)

_ENTRY_LABELS = {
    "keeper": "keeper fast",
    "resistance": "resistance flip",
    "johnwick": "john wick",
    "ib": "initial balance",
}
_ENTRY_MATCH = {
    "keeper": ("keeper",),
    "resistance": ("resistance",),
    "johnwick": ("johnwick", "john wick"),
    "ib": ("ib", "initial balance"),
}


def _coin_key(pair: str) -> str:
    return str(pair or "").upper().replace("/", "").replace("-", "").strip()


def clear_cache() -> None:
    _CACHE["key"] = None
    _CACHE["coins"] = {}


def _num(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _load_coins(models_file) -> dict:
    try:
        p = Path(models_file or MODELS_FILE)
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
        if _CACHE.get("key") != key:
            doc = json.loads(p.read_text(encoding="utf-8"))
            coins = {}
            for coin, models in (doc.get("models") or {}).items():
                if isinstance(models, dict):
                    models = [models]
                coins[_coin_key(coin)] = list(models or [])
            _CACHE["key"] = key
            _CACHE["coins"] = coins
        return _CACHE.get("coins") or {}
    except Exception:
        return {}


def _record_block(model: dict):
    rec = model.get("record")
    if not isinstance(rec, dict):
        return None
    for key in ("whole_year", "whole", "fresh"):
        block = rec.get(key)
        if isinstance(block, dict) and "passes" in block:
            return block
    return None


def _exit_text(model: dict) -> str:
    parts = []
    par = model.get("params") if isinstance(model.get("params"), dict) else {}
    for key in ("shared_exit", "exit_rule", "exit", "entry_rule"):
        val = par.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    ex = model.get("exit")
    if isinstance(ex, dict):
        for key in ("goal", "stop", "hold_min", "hold_days", "rule"):
            if ex.get(key) is not None:
                parts.append(f"{key} {ex.get(key)}")
    for key in ("target", "stop"):
        val = par.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(f"{key} {val.strip()}")
    for key in ("plain_rule", "exit_rule", "verdict"):
        val = model.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    seen = []
    for text in parts:
        if text not in seen:
            seen.append(text)
    return " ; ".join(seen)


def _best_exit(model: dict) -> dict:
    par = model.get("params") if isinstance(model.get("params"), dict) else {}
    ex = model.get("exit") if isinstance(model.get("exit"), dict) else {}
    text = _exit_text(model)
    goal = None
    for src, key in ((model, "goal_pct"), (par, "goal_pct"),
                     (par, "target_pct"), (ex, "goal_pct")):
        v = _num(src.get(key))
        if v is not None and v > 0:
            goal = v
            break
    if goal is None:
        v = _num(ex.get("goal"))
        if v is not None and v > 0:
            goal = v * 100.0 if v <= 1.0 else v
    if goal is None:
        m = _GOAL_RE.search(text) or _TARGET_RE.search(text)
        if m:
            v = _num(m.group(1))
            if v is not None and v > 0:
                goal = v
    stop = None
    for src, key in ((model, "stop_pct"), (par, "stop_pct"),
                     (par, "stop_under_level_pct"), (ex, "stop_pct")):
        v = _num(src.get(key))
        if v is not None and v > 0:
            stop = v
            break
    if stop is None:
        v = _num(ex.get("stop"))
        if v is not None and v > 0:
            stop = v * 100.0 if v <= 1.0 else v
    if stop is None:
        m = _STOP_RE.search(text)
        if m:
            v = _num(m.group(1))
            if v is not None and v > 0:
                stop = v
    hold = None
    for src, key in ((model, "hold_min"), (par, "hold_min"),
                     (ex, "hold_min"), (ex, "hold_bars")):
        v = _num(src.get(key))
        if v is not None and v > 0:
            hold = int(v)
            break
    if hold is None:
        m = _HOLD_RE.search(text)
        if m:
            v = _num(m.group(1))
            if v is not None and v > 0:
                hold = int(v)
    return {
        "goal_pct": goal,
        "stop_pct": stop,
        "hold_min": hold,
        "text": text[:800],
    }


def _entry_from_params(key: str, params: dict) -> str:
    entries = params.get("entries") if isinstance(params, dict) else None
    if not isinstance(entries, list):
        return ""
    keys = _ENTRY_MATCH.get(key, (key,))
    for raw in entries:
        s = str(raw or "")
        low = s.lower()
        norm = low.replace(" ", "")
        if any(k and (k in low or k.replace(" ", "") in norm) for k in keys):
            m = re.match(r"^\s*[a-z]\s+([^:]+):\s*(.*)$", s, re.I)
            return (m.group(2) if m else s).strip()
    return ""


def _best_entry(model: dict, block: dict) -> dict:
    par = model.get("params") if isinstance(model.get("params"), dict) else {}
    sb = block.get("setup_breakdown")
    if isinstance(sb, dict) and sb:
        def _score(item):
            k, v = item
            v = v if isinstance(v, dict) else {}
            return (float(v.get("net_usd") or 0.0),
                    float(v.get("trades") or 0.0),
                    float(v.get("win_rate_pct") or 0.0), str(k))
        key = max(sb.items(), key=_score)[0]
        k_low = str(key).lower()
        label = _ENTRY_LABELS.get(k_low, str(key))
        text = _entry_from_params(k_low, par)
        if not text:
            text = str(par.get("shared_exit") or model.get("plain_rule") or "")
        mode = "momentum" if k_low == "keeper" else "pattern"
        return {"setup": label, "text": text[:400], "mode": mode}
    entry = par.get("entry")
    label = str(entry or model.get("pattern") or model.get("family")
                or "setup")
    family = str(model.get("family") or "").lower()
    pattern = str(model.get("pattern") or "").lower()
    mode = "momentum" if ("keeper" in family or "fast" in family
                          or "momentum" in pattern) else "pattern"
    text = label
    if isinstance(entry, str) and entry.strip():
        text = entry.strip()
    else:
        pr = str(model.get("plain_rule") or "")
        first = pr.split(".")[0].strip() if pr else ""
        text = first or label
    return {"setup": label, "text": text[:400], "mode": mode}


def _summary(coin: str, model: dict):
    if str(model.get("status") or "").lower() != "edge_only_note":
        return None
    block = _record_block(model)
    if not block:
        return None
    passes = _num(block.get("passes"))
    if passes is None:
        return None
    starts = _num(block.get("starts"))
    if starts is None or starts <= 0:
        starts = float(WHOLE_YEAR_STARTS)
    median_days = _num(block.get("median_days"))
    net_usd = _num(block.get("net_usd"))
    if net_usd is None:
        net_usd = 0.0
    return {
        "coin": coin,
        "model_id": model.get("model_id"),
        "status": model.get("status"),
        "family": model.get("family"),
        "pattern": model.get("pattern"),
        "passes": int(passes),
        "starts": int(starts),
        "pass_rate": round(float(passes) / float(starts), 4),
        "median_days": median_days,
        "net_usd": float(net_usd),
        "win_rate_pct": _num(block.get("win_rate_pct")),
        "trades": _num(block.get("trades")),
        "floor_touches": _num(block.get("floor_touches")),
        "best_entry": _best_entry(model, block),
        "best_exit": _best_exit(model),
    }


def best_setup(pair: str, models_file=None):
    """The coin's best tested setup: highest passes, then net dollars."""
    coins = _load_coins(models_file)
    key = _coin_key(pair)
    models = coins.get(key) or []
    cands = []
    for model in models:
        if not isinstance(model, dict):
            continue
        s = _summary(key, model)
        if s is not None:
            cands.append(s)
    if not cands:
        return None
    cands.sort(key=lambda s: (
        -int(s.get("passes") or 0),
        -float(s.get("net_usd") or 0.0),
        float(s.get("floor_touches") or 0.0),
        float(s.get("trades") or 0.0),
        str(s.get("model_id") or ""),
    ))
    return cands[0]


def best_goal_pct(pair: str, models_file=None):
    """The numeric exit goal of the coin's best tested setup, else None."""
    s = best_setup(pair, models_file=models_file)
    if not s:
        return None
    g = _num((s.get("best_exit") or {}).get("goal_pct"))
    return float(g) if (g is not None and g > 0) else None
