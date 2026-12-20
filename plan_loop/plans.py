"""Action plans: full rule = entry, exit, stop, hold, tide switch, sleeve.

A plan is a plain dict so it can be written to the small settings file.
All bars are 5 minutes.  No 1-minute burst rule is in the catalog (they
failed on both tapes).
"""
from __future__ import annotations

from . import config as C

# Entry/exit rule templates.
RULES = {
    "dip_2h_24h": {
        "desc": "2h dip >= 3% below the 2h average while above the 24h average",
        "entry": {"type": "dip", "ma_fast": 24, "ma_slow": 576, "dip_pct": 3.0},
        "exit": {"type": "target", "target_pct": 3.0},
        "stop_pct": 5.0,
        "hold_bars": 288,      # 24h
    },
    "dip_2h_7d": {
        "desc": "2h dip >= 3% below the 2h average while above the 7d average",
        "entry": {"type": "dip", "ma_fast": 24, "ma_slow": 2016, "dip_pct": 3.0},
        "exit": {"type": "target", "target_pct": 3.0},
        "stop_pct": 5.0,
        "hold_bars": 288,      # 24h
    },
    "dip_2h_24h_tight": {
        "desc": "2h dip >= 3% above the 24h average, tight 3% stop",
        "entry": {"type": "dip", "ma_fast": 24, "ma_slow": 576, "dip_pct": 3.0},
        "exit": {"type": "target", "target_pct": 3.0},
        "stop_pct": 3.0,
        "hold_bars": 288,      # 24h
    },
    "dip_2h_7d_tight": {
        "desc": "2h dip >= 3% above the 7d average, tight 3% stop",
        "entry": {"type": "dip", "ma_fast": 24, "ma_slow": 2016, "dip_pct": 3.0},
        "exit": {"type": "target", "target_pct": 3.0},
        "stop_pct": 3.0,
        "hold_bars": 288,      # 24h
    },
    "dip_4h_7d": {
        "desc": "4h dip >= 4% below the 4h average while above the 7d average",
        "entry": {"type": "dip", "ma_fast": 48, "ma_slow": 2016, "dip_pct": 4.0},
        "exit": {"type": "target", "target_pct": 4.0},
        "stop_pct": 5.0,
        "hold_bars": 576,      # 48h
    },
    "mom_8h": {
        "desc": "8h momentum >= 10%, target 15%",
        "entry": {"type": "mom", "bars": 96, "min_pct": 10.0},
        "exit": {"type": "target", "target_pct": 15.0},
        "stop_pct": 6.0,
        "hold_bars": 576,      # 48h
    },
    "mom_8h_12": {
        "desc": "8h momentum >= 8%, target 12%",
        "entry": {"type": "mom", "bars": 96, "min_pct": 8.0},
        "exit": {"type": "target", "target_pct": 12.0},
        "stop_pct": 5.0,
        "hold_bars": 576,      # 48h
    },
    "mom_4h": {
        "desc": "4h momentum >= 5%, target 8%",
        "entry": {"type": "mom", "bars": 48, "min_pct": 5.0},
        "exit": {"type": "target", "target_pct": 8.0},
        "stop_pct": 4.0,
        "hold_bars": 288,      # 24h
    },
    "breakout_8h": {
        "desc": "close above the last 8h high, above the 24h average",
        "entry": {"type": "breakout", "bars": 96, "trend_ma": 288},
        "exit": {"type": "target", "target_pct": 8.0},
        "stop_pct": 4.0,
        "hold_bars": 576,      # 48h
    },
    "panic_drop": {
        "desc": "24h drop >= 5% while above the 7d average",
        "entry": {"type": "drop", "bars": 288, "max_pct": -5.0, "trend_ma": 2016},
        "exit": {"type": "target", "target_pct": 4.0},
        "stop_pct": 5.0,
        "hold_bars": 576,      # 48h
    },
}

# Tide switches: when the plan must be in cash.
TIDES = {
    "none": "always in the market",
    "btc_ma288": "BTC above its 24h moving average",
    "btc_ma576": "BTC above its 48h moving average",
    "breadth_mom288": "median 24h coin momentum above zero",
    "btc_daily_ma7": "BTC daily close above its 7-day daily moving average",
}


def plan_id(sleeve: int, rule: str, tide: str, alloc_frac: float) -> str:
    return f"{sleeve}-{rule}-{tide}-a{int(round(alloc_frac * 100)):02d}"


def make_plan(sleeve: int, rule: str, tide: str, alloc_frac: float) -> dict:
    spec = RULES[rule]
    exit_spec = dict(spec["exit"])
    return {
        "id": plan_id(sleeve, rule, tide, alloc_frac),
        "sleeve": int(sleeve),
        "alloc_frac": float(alloc_frac),
        "fee_side_pct": float(C.FEE_SIDE_PCT[int(sleeve)]),
        "entry_spec": dict(spec["entry"]),
        "stop_pct": float(spec["stop_pct"]),
        "hold_bars": int(spec["hold_bars"]),
        "tide": tide,
        "entry": rule,
        "entry_desc": spec["desc"],
        "exit_type": exit_spec["type"],
        "target_pct": float(exit_spec.get("target_pct") or 0.0),
        "fade_ma": exit_spec.get("fade_ma"),
        "tide_desc": TIDES[tide],
    }


def build_catalog() -> list[dict]:
    """Every (sleeve, rule, tide, alloc) plan in the test set."""
    out = []
    for sleeve in C.SLEEVES:
        for rule in RULES:
            for tide in TIDES:
                for alloc in C.ALLOC_FRACS:
                    out.append(make_plan(sleeve, rule, tide, alloc))
    return out


def plans_for_sleeve(sleeve: int) -> list[dict]:
    return [p for p in build_catalog() if p["sleeve"] == int(sleeve)]


def watch_factor(tape) -> float:
    """How many 5m plan bars fit in one tape bar (12 on hourly bars, 1 on 5m)."""
    try:
        if tape.n_bars < 2:
            return 1.0
        step = int(tape.ts[1] - tape.ts[0])
        if step <= 0:
            return 1.0
        return max(1.0, float(step) / 300.0)
    except Exception:
        return 1.0


def to_watch_plan(plan: dict, tape) -> dict:
    """Convert a 5m-bar plan to the tape's bar size (hourly live watch).

    Bar counts become hours: a 2h dip stays 2 bars, a 7d average stays 168
    bars on an hourly tape.  A 5m tape returns the plan unchanged.
    """
    f = watch_factor(tape)
    if f <= 1.0:
        return plan
    out = dict(plan)

    def conv(v):
        return max(1, int(round(float(v) / f)))

    spec = dict(plan.get("entry_spec") or {})
    for key in ("bars", "ma_fast", "ma_slow", "hold_ma", "trend_ma", "score_ma"):
        if key in spec and isinstance(spec[key], (int, float)):
            spec[key] = conv(spec[key])
    out["entry_spec"] = spec
    out["hold_bars"] = conv(plan["hold_bars"])
    tide = str(plan.get("tide", "none"))
    for prefix in ("btc_ma", "btc_mom", "breadth_ma", "breadth_mom"):
        suffix = tide[len(prefix):]
        if tide.startswith(prefix) and suffix.isdigit():
            out["tide"] = prefix + str(conv(suffix))
            break
    out["watch_timeframe"] = "hourly"
    return out
