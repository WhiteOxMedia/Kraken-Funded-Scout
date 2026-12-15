"""push_rule.py — old push thresholds cleared at Round 12 reset.

The only live push thresholds now belong to the clean racer config:
sandbox/racer_config.json (and the Scratch copy in kraken_scout/racer_config.json).
"""
import json
from pathlib import Path

def _cfg():
    for p in (Path(__file__).resolve().parent / "racer_config.json",
              Path.home() / "OneDrive" / "Documents" / "WindowsPowerShell" / "sandbox" / "racer_config.json"):
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {}

def _tier_key(balance):
    """The config key for a tier: 1000 -> "1k", 10000 -> "10k"."""
    tiers = _cfg().get("tiers", {})
    try:
        b = float(balance)
    except (TypeError, ValueError):
        return None
    best = None
    for key, cfg in tiers.items():
        try:
            start = float(cfg.get("start"))
        except (TypeError, ValueError, AttributeError):
            continue
        if abs(b - start) <= 0.5:
            return key
        if start <= b + 0.5 and (best is None or start > best[0]):
            best = (start, key)
    if best:
        return best[1]
    # A balance just under the first start still belongs to that tier.
    near = []
    for key, cfg in tiers.items():
        try:
            near.append((abs(b - float(cfg.get("start"))), key))
        except (TypeError, ValueError, AttributeError):
            continue
    return min(near)[1] if near else None


def push_usd(balance=None):
    tiers = _cfg().get("tiers", {})
    key = _tier_key(balance)
    if not key:
        return None
    try:
        return float(tiers.get(key, {}).get("push_usd"))
    except (TypeError, ValueError):
        return None

def reached(net, balance=None):
    u = push_usd(balance)
    if u is None:
        return False
    try:
        return float(net) >= float(u)
    except Exception:
        return False
