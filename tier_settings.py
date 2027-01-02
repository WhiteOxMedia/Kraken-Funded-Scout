"""Per-tier saved console settings (Jan 1 2027, Anthony's rule).

One saved block per funded tier ($1k, $10k, $25k, $100k).  A block holds
that tier's six rule switches, sizing, exit choice, push move percent,
floor and worth floor.  A tier change loads the target tier's block; if
the tier has no block yet, the block is seeded from the live console
values (with safe defaults for any missing value), written under that
tier only, and never written over another tier's block.

The blocks live in console_tier_settings.json (or SCOUT_TIER_SETTINGS_FILE).
This module never writes console_state.json: the console keeps that file's
single-writer contract and saves the loaded state through its own saver.
"""
from __future__ import annotations

import copy
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIER_KEYS = ("1k", "10k", "25k", "100k")
TIER_LABELS = {
    "1k": "$1,000",
    "10k": "$10,000",
    "25k": "$25,000",
    "100k": "$100,000",
}
RULE_KEYS = (
    "rule1_cushion_on",
    "rule2_coast_on",
    "rule3_breakeven_on",
    "rule4_streak_on",
    "rule5_filter_on",
    "rule6_one_open_on",
)
FLOORS = {
    "1k": 970.0,
    "10k": 9700.0,
    "25k": 24250.0,
    "100k": 97000.0,
}
TIER_BY_AMOUNT = {
    1000: "1k",
    10000: "10k",
    25000: "25k",
    100000: "100k",
}
# FIXED TIER SHAPES (Anthony approved Jan 1 2027 from the frozen-twin rows):
#   $10k:  one $3,000 slot; 99.1% pass, about 25 floor hits in 2,760 starts
#   $25k:  two $3,000 slots; 93.1% pass, 16 floor hits (vs 79.2% / 573 at $6,000)
#   $100k: eight $7,500 slots (unchanged)
# $1k is the balance-switched shape below.
TIER_FIXED_SHAPES = {
    "10k": {"slots": 1, "slot_count": 1, "slot_usd": 3000.0,
            "money_cap_usd": 3000.0},
    "25k": {"slots": 2, "slot_count": 2, "slot_usd": 3000.0,
            "money_cap_usd": 6000.0},
    "100k": {"slots": 8, "slot_count": 8, "slot_usd": 7500.0,
             "money_cap_usd": 60000.0},
}
# THE $1k SHAPE (Anthony, Jan 1 2027): below the switch balance one trade
# at a time with the tested $700 ticket; from the switch balance two $500
# slots, both able to be open at once ($1,000 exposure, $70 buffer at the
# default $1,070 switch).  The switch balance is the one dial Anthony can
# correct; the two shapes stay fixed.
ONE_K_SWITCH_USD = 1070.0
ONE_K_LOW_SHAPE = {
    "slots": 1,
    "slot_count": 1,
    "slot_usd": 700.0,
    "money_cap_usd": 700.0,
}
ONE_K_HIGH_SHAPE = {
    "slots": 2,
    "slot_count": 2,
    "slot_usd": 500.0,
    "money_cap_usd": 1000.0,
}
# The existing bot order floor ($50) and the spread cap (2.5%) stay as they
# are.  A proposed ticket below the spread-clearing floor at the pair's own
# spread is never opened (racer_live._open_position).
MIN_TICKET_USD = 50.0
SPREAD_CAP_PCT = 2.5
ONE_K_PUSH_FIGURE_USD = 0.10
_ALIASES = {
    "1k": "1k", "1000": "1k", "1": "1k",
    "10k": "10k", "10000": "10k", "10": "10k",
    "25k": "25k", "25000": "25k", "25": "25k",
    "100k": "100k", "100000": "100k", "100": "100k",
}
DEFAULT_SIZING = {
    "rule": "solved_slot",
    "slot_usd": 5000.0,
    "size_frac": 0.0,
    "risk_mode": "percent",
    "risk_value": 0.05,
    "climb_strictness": 1.0,
}
DEFAULT_EXIT_CHOICE = {
    "mode": "A",
    "family": "thrust",
    "goal": 0.03022,
    "stop": 0.02671,
    "hold": 1127,
    "partial": "none",
    "ladder": "none",
    "trail": None,
    "exit_checks": 4,
}
DEFAULT_PUSH_MOVE_PCT = 0.05
DEFAULT_WORTH_FLOOR = 0.0
# The crash-bid saved-settings switch is allowed on the $25k tier only.
CRASH_BID_TIERS = ("25k",)
CRASH_BID_DEFAULTS = {
    "x_pct": 4.0,
    "target_pct": 2.0,
    "hold_min": 240,
    "ticket_usd": 3000.0,
    "stop_pct": 0.0,
}
CRASH_BID_TIDE_TABLE = {"RISING": 2, "FLAT": 1, "OUT": 1}


def tier_key(value) -> str:
    """Turn a tier amount, label or short key into '1k'/'10k'/'25k'/'100k'."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"unknown tier {value!r}")
    if isinstance(value, (int, float)):
        key = TIER_BY_AMOUNT.get(int(value))
        if key:
            return key
    raw = str(value).strip().lower().replace("$", "").replace(",", "")
    raw = raw.replace("_", "").replace(" ", "")
    if raw in _ALIASES:
        return _ALIASES[raw]
    raise ValueError(f"unknown tier {value!r}")


def _store_path(path=None) -> Path:
    if path is not None:
        return Path(path)
    env = os.environ.get("SCOUT_TIER_SETTINGS_FILE")
    return Path(env) if env else ROOT / "console_tier_settings.json"


def _read_racer_config(racer_config=None, racer_config_path=None) -> dict:
    if isinstance(racer_config, dict):
        return racer_config
    p = (Path(racer_config_path) if racer_config_path
         else ROOT / "racer_config.json")
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _apply_saved_tier_shape(key: str, sizing: dict) -> dict:
    """Saved blocks always hold their tier's approved slot shape."""
    if key in TIER_FIXED_SHAPES:
        sizing.update(copy.deepcopy(TIER_FIXED_SHAPES[key]))
    elif key == "1k":
        try:
            switch = float(sizing.get("slot_switch_balance_usd")
                           or ONE_K_SWITCH_USD)
        except (TypeError, ValueError):
            switch = ONE_K_SWITCH_USD
        sizing.update(copy.deepcopy(ONE_K_HIGH_SHAPE))
        sizing["slot_switch_balance_usd"] = switch
    return sizing


def one_k_shape(balance=None, switch_usd=None, path=None) -> dict:
    """The $1k active slot shape for one balance.

    Below the switch balance: one slot at the $700 crash-bid ticket.  From
    the switch balance: two $500 slots, $1,000 combined cap.  With no
    balance the start (low) shape is returned.  The saved block can change
    only the switch balance.
    """
    sw = ONE_K_SWITCH_USD if switch_usd is None else float(switch_usd)
    if switch_usd is None:
        block = get_block("1k", path=path) or {}
        sizing = block.get("sizing") if isinstance(block, dict) else {}
        if isinstance(sizing, dict) and sizing.get("slot_switch_balance_usd") is not None:
            try:
                sw = float(sizing["slot_switch_balance_usd"])
            except (TypeError, ValueError):
                sw = ONE_K_SWITCH_USD
    try:
        bal = float(balance) if balance is not None else None
    except (TypeError, ValueError):
        bal = None
    active = ONE_K_HIGH_SHAPE if (bal is not None and bal >= sw) else ONE_K_LOW_SHAPE
    return {"tier": "1k", **copy.deepcopy(active),
            "slot_switch_balance_usd": sw,
            "low_slots": ONE_K_LOW_SHAPE["slots"],
            "low_slot_usd": ONE_K_LOW_SHAPE["slot_usd"],
            "high_slots": ONE_K_HIGH_SHAPE["slots"],
            "high_slot_usd": ONE_K_HIGH_SHAPE["slot_usd"],
            "max_slots": ONE_K_HIGH_SHAPE["slots"],
            "spread_cap_pct": SPREAD_CAP_PCT,
            "min_ticket_usd": MIN_TICKET_USD}


def slot_shape_for_tier(tier, path=None, balance=None) -> dict:
    """Return a tier's slot shape from its saved block.

    $10k: one $3,000 slot; $25k: two $3,000 slots (cap $6,000); $100k:
    eight $7,500 slots (cap $60,000).  The $1k tier switches on balance:
    one $700 slot below the saved switch balance (default $1,070), two
    $500 slots from it with a $1,000 cap.
    """
    key = tier_key(tier)
    if key == "1k":
        return one_k_shape(balance=balance, path=path)
    block = get_block(key, path=path)
    sizing = (block or {}).get("sizing") if isinstance(block, dict) else {}
    sizing = sizing if isinstance(sizing, dict) else {}
    _fixed = TIER_FIXED_SHAPES.get(key, {})
    slots = int(sizing.get("slots") or sizing.get("slot_count")
                or _fixed.get("slots") or 1)
    slot_usd = float(sizing.get("slot_usd")
                     or _fixed.get("slot_usd") or DEFAULT_SIZING["slot_usd"])
    cap = sizing.get("money_cap_usd")
    if cap is None:
        cap = _fixed.get("money_cap_usd", slots * slot_usd)
    return {"tier": key, "slots": slots, "slot_count": slots,
            "slot_usd": slot_usd, "money_cap_usd": float(cap),
            "max_slots": slots, "spread_cap_pct": SPREAD_CAP_PCT,
            "min_ticket_usd": MIN_TICKET_USD}


def default_block(tier) -> dict:
    """Defaults for a tier that has no block and no live state to seed from."""
    key = tier_key(tier)
    block = {
        "tier": key,
        "label": TIER_LABELS[key],
        **{rule_key: True for rule_key in RULE_KEYS},
        "sizing": _apply_saved_tier_shape(key, copy.deepcopy(DEFAULT_SIZING)),
        "exit_choice": copy.deepcopy(DEFAULT_EXIT_CHOICE),
        "push_move_pct": DEFAULT_PUSH_MOVE_PCT,
        "floor": float(FLOORS[key]),
        "worth_floor": DEFAULT_WORTH_FLOOR,
        "set_at": None,
    }
    return block


def snapshot_live_values(tier, console_state=None, *, racer_config=None,
                         racer_config_path=None) -> dict:
    """Build a block from the current live console/config values."""
    key = tier_key(tier)
    cs = console_state if isinstance(console_state, dict) else {}
    block = default_block(key)
    for rule_key in RULE_KEYS:
        block[rule_key] = bool(cs.get(rule_key, True))
    try:
        if cs.get("push_move_pct") is not None:
            block["push_move_pct"] = round(float(cs["push_move_pct"]), 3)
    except (TypeError, ValueError):
        pass
    worth = cs.get("worth_floor_frac", cs.get("worth_floor"))
    if worth is not None:
        try:
            block["worth_floor"] = float(worth)
        except (TypeError, ValueError):
            pass

    cfg = _read_racer_config(racer_config, racer_config_path)
    tiers = cfg.get("tiers") if isinstance(cfg.get("tiers"), dict) else {}
    tcfg = tiers.get(key) if isinstance(tiers.get(key), dict) else {}
    active = (cfg.get("active_setting")
              if isinstance(cfg.get("active_setting"), dict) else {})

    if tcfg.get("floor") is not None:
        try:
            block["floor"] = float(tcfg["floor"])
        except (TypeError, ValueError):
            pass
    sizing = block["sizing"]
    if active.get("sizing_rule"):
        sizing["rule"] = str(active["sizing_rule"])
    for src_key, dst_key in (("slot_usd", "slot_usd"),
                             ("size_frac", "size_frac")):
        if tcfg.get(src_key) is not None:
            try:
                sizing[dst_key] = float(tcfg[src_key])
            except (TypeError, ValueError):
                pass
    _apply_saved_tier_shape(key, sizing)
    for src_key in ("risk_mode", "risk_value"):
        if active.get(src_key) is not None:
            sizing[src_key] = active[src_key]
    if cs.get("climb_strictness") is not None:
        try:
            sizing["climb_strictness"] = float(cs["climb_strictness"])
        except (TypeError, ValueError):
            pass

    exit_choice = block["exit_choice"]
    if active.get("family"):
        exit_choice["family"] = str(active["family"])
    for field in ("goal", "stop", "hold", "partial", "ladder", "trail"):
        if field in active:
            exit_choice[field] = active[field]
    if cs.get("exit_checks") is not None:
        try:
            exit_choice["exit_checks"] = int(cs["exit_checks"])
        except (TypeError, ValueError):
            pass
    return block


def load_store(path=None) -> dict:
    """Read the saved tier blocks; missing/corrupt data yields an empty store."""
    p = _store_path(path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        doc = {}
    if not isinstance(doc, dict):
        doc = {}
    blocks = doc.get("blocks")
    if not isinstance(blocks, dict):
        # Also accept a legacy flat {"1k": {...}} shape.
        blocks = {k: v for k, v in doc.items()
                  if k in TIER_KEYS and isinstance(v, dict)}
    clean = {str(k): copy.deepcopy(v) for k, v in blocks.items()
             if isinstance(v, dict)}
    return {"version": 1, "blocks": clean}


def save_store(doc: dict, path=None) -> None:
    """Atomically write the tier blocks file."""
    p = _store_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=False),
                   encoding="utf-8")
    os.replace(tmp, p)


def get_block(tier, path=None) -> dict | None:
    """Return a copy of one tier's block, or None when it has no block."""
    try:
        key = tier_key(tier)
    except ValueError:
        return None
    store = load_store(path)
    block = store["blocks"].get(key)
    return copy.deepcopy(block) if isinstance(block, dict) else None


def crash_bid_for_tier(tier, block=None, path=None) -> dict | None:
    """Saved crash-bid settings for the $25k tier only, else None.

    The switch lives in that tier's saved block: entry_mode must be
    crash-bid and the block carries the crash-bid parameters and the tide
    slot table.  No other tier can pick it up, even if a block were edited
    to contain the same keys.
    """
    try:
        key = tier_key(tier)
    except ValueError:
        return None
    if key not in CRASH_BID_TIERS:
        return None
    if block is None:
        block = get_block(key, path=path)
    if not isinstance(block, dict) or not block:
        return None
    mode = str(block.get("entry_mode") or "").strip().lower()
    raw = block.get("crash_bid")
    if mode not in ("crash-bid", "crash_bid"):
        return None
    raw = raw if isinstance(raw, dict) else {}
    try:
        import crash_bid_mode as _cbm
        params = _cbm.crash_bid_params(
            raw.get("x_pct", CRASH_BID_DEFAULTS["x_pct"]),
            raw.get("target_pct", CRASH_BID_DEFAULTS["target_pct"]),
            raw.get("hold_min", CRASH_BID_DEFAULTS["hold_min"]),
            raw.get("ticket_usd", CRASH_BID_DEFAULTS["ticket_usd"]),
            raw.get("stop_pct", CRASH_BID_DEFAULTS["stop_pct"]),
        )
    except Exception:
        return None
    table = block.get("tide_slot_table")
    clean_table = {}
    if isinstance(table, dict):
        for state in ("RISING", "FLAT", "OUT"):
            try:
                clean_table[state] = max(1, int(table.get(state)
                                              or CRASH_BID_TIDE_TABLE[state]))
            except (TypeError, ValueError):
                clean_table[state] = int(CRASH_BID_TIDE_TABLE[state])
    else:
        clean_table = dict(CRASH_BID_TIDE_TABLE)
    return {
        "tier": key,
        "entry_mode": "crash-bid",
        "crash_bid": params,
        "tide_slot_table": clean_table,
    }


def ensure_block(tier, *, console_state=None, path=None, racer_config=None,
                 racer_config_path=None, now=None, write=True):
    """Return (block, created).

    An existing block is returned unchanged.  A missing block is seeded
    from the live console values (never from blank defaults when live
    values exist), stamped, and written under THIS tier key only; every
    other tier's block is left exactly as it was.
    """
    key = tier_key(tier)
    store = load_store(path)
    blocks = store["blocks"]
    existing = blocks.get(key)
    if isinstance(existing, dict) and existing:
        return copy.deepcopy(existing), False
    block = snapshot_live_values(
        key, console_state=console_state, racer_config=racer_config,
        racer_config_path=racer_config_path)
    stamp = now if now is not None else datetime.now(timezone.utc)
    if isinstance(stamp, datetime):
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        stamp = stamp.astimezone(timezone.utc).isoformat(timespec="seconds")
    block["set_at"] = str(stamp)
    blocks[key] = copy.deepcopy(block)
    if write:
        save_store(store, path)
    return copy.deepcopy(block), True


def update_block_from_state(tier, console_state, *, path=None, now=None) -> dict:
    """Save changed live dials into the current tier's own block only."""
    key = tier_key(tier)
    cs = console_state if isinstance(console_state, dict) else {}
    store = load_store(path)
    block = store["blocks"].get(key)
    if not isinstance(block, dict):
        block = snapshot_live_values(key, console_state=cs)
    for rule_key in RULE_KEYS:
        if rule_key in cs:
            block[rule_key] = bool(cs[rule_key])
    if cs.get("push_move_pct") is not None:
        try:
            block["push_move_pct"] = round(float(cs["push_move_pct"]), 3)
        except (TypeError, ValueError):
            pass
    if cs.get("worth_floor_frac") is not None:
        try:
            block["worth_floor"] = float(cs["worth_floor_frac"])
        except (TypeError, ValueError):
            pass
    sizing = dict(block.get("sizing") or DEFAULT_SIZING)
    if cs.get("climb_strictness") is not None:
        try:
            sizing["climb_strictness"] = float(cs["climb_strictness"])
        except (TypeError, ValueError):
            pass
    block["sizing"] = sizing
    exit_choice = dict(block.get("exit_choice") or DEFAULT_EXIT_CHOICE)
    if cs.get("exit_checks") is not None:
        try:
            exit_choice["exit_checks"] = int(cs["exit_checks"])
        except (TypeError, ValueError):
            pass
    block["exit_choice"] = exit_choice
    stamp = now if now is not None else datetime.now(timezone.utc)
    if isinstance(stamp, datetime):
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        stamp = stamp.astimezone(timezone.utc).isoformat(timespec="seconds")
    block["set_at"] = str(stamp)
    block["tier"] = key
    block["label"] = TIER_LABELS[key]
    store["blocks"][key] = copy.deepcopy(block)
    save_store(store, path)
    return copy.deepcopy(block)


def apply_block(block: dict, console_state=None, *, tier_key=None) -> dict:
    """Return a console_state copy with the block's settings applied."""
    out = copy.deepcopy(console_state) if isinstance(console_state, dict) else {}
    key = None
    if tier_key is not None:
        try:
            key = globals()["tier_key"](tier_key)
        except ValueError:
            key = None
    if key is None and block.get("tier"):
        try:
            key = globals()["tier_key"](block["tier"])
        except ValueError:
            key = None
    if key is not None:
        out["tier"] = TIER_LABELS[key]
    for rule_key in RULE_KEYS:
        if rule_key in block:
            out[rule_key] = bool(block[rule_key])
    if block.get("push_move_pct") is not None:
        try:
            out["push_move_pct"] = round(float(block["push_move_pct"]), 3)
        except (TypeError, ValueError):
            pass
    if "worth_floor" in block:
        try:
            out["worth_floor_frac"] = float(block["worth_floor"])
        except (TypeError, ValueError):
            pass
    elif block.get("worth_floor_frac") is not None:
        try:
            out["worth_floor_frac"] = float(block["worth_floor_frac"])
        except (TypeError, ValueError):
            pass
    if block.get("floor") is not None:
        try:
            out["floor"] = float(block["floor"])
        except (TypeError, ValueError):
            pass
    if isinstance(block.get("sizing"), dict):
        out["sizing"] = copy.deepcopy(block["sizing"])
        if block["sizing"].get("climb_strictness") is not None:
            try:
                out["climb_strictness"] = float(
                    block["sizing"]["climb_strictness"])
            except (TypeError, ValueError):
                pass
    if isinstance(block.get("exit_choice"), dict):
        out["exit_choice"] = copy.deepcopy(block["exit_choice"])
        if block["exit_choice"].get("exit_checks") is not None:
            try:
                out["exit_checks"] = int(block["exit_choice"]["exit_checks"])
            except (TypeError, ValueError):
                pass
    return out


def activate_tier(tier, *, console_state=None, path=None, racer_config=None,
                  racer_config_path=None, now=None, write=True):
    """Load a tier's block (seeding it from live values when missing).

    Returns (new_console_state, block, created).  This function writes
    the blocks file only; the caller saves console_state through its
    single owner.
    """
    key = tier_key(tier)
    block, created = ensure_block(
        key, console_state=console_state, path=path,
        racer_config=racer_config, racer_config_path=racer_config_path,
        now=now, write=write)
    return apply_block(block, console_state, tier_key=key), block, created


def readout(tier, block=None) -> str:
    """Small one-line readout: current tier and when its block was last set."""
    key = tier_key(tier)
    when = (block or {}).get("set_at") if isinstance(block, dict) else None
    when_txt = str(when) if when else "not set yet"
    return f"Tier {TIER_LABELS[key]} — settings block last set {when_txt}"
