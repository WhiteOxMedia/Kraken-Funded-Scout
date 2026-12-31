"""Tests for the twin arms A (market-state), B (coin matrix), C (liquidity gate).

Paper-study code only. All arms default OFF and live Scout is untouched.
Run: python test_twin_arms_20261231.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

PASS = FAIL = 0
FAILED = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        FAILED.append(name)
        print("FAIL  " + name + "  " + str(detail))


def _clear_arm_env(saved):
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def main():
    import paper_twin_2026_12_29 as tw
    saved = {k: os.environ.get(k) for k in (
        "TWIN_ARM", "TWIN_ARM_A", "TWIN_ARM_B", "TWIN_ARM_C",
        "TWIN_LIQ_MODE", "TWIN_COIN_MODELS_FILE", "TWIN_LIQ_FILE")}
    try:
        # ── 1. data files live in the repo next to the twin ─────────────
        cm_path = ROOT / "coin_models_fit.json"
        lq_path = ROOT / "liquidity_calibration.json"
        check("data: coin_models_fit.json is in the repo root", cm_path.is_file())
        check("data: liquidity_calibration.json is in the repo root", lq_path.is_file())
        cm = json.loads(cm_path.read_text(encoding="utf-8"))
        lq = json.loads(lq_path.read_text(encoding="utf-8"))
        models = cm.get("models") or {}
        thresholds = lq.get("thresholds") or {}
        check("data: coin models cover all 54 twin coins",
              set(models) == set(tw.COINS) and len(models) == 54,
              [c for c in tw.COINS if c not in models][:5])
        check("data: every coin model has goal/stop/hold",
              all(isinstance(m, dict) and m.get("goal_pct") and m.get("stop_pct")
                  and m.get("hold_min") for m in models.values()))
        check("data: liquidity thresholds cover all 54 twin coins",
              set(thresholds) == set(tw.COINS) and len(thresholds) == 54)
        check("data: liquidity modes p20/p40/flat2000 are present",
              all(set(("p20_usd_per_min", "p40_usd_per_min",
                       "flat2000_usd_per_min")) <= set(v)
                  for v in thresholds.values()))

        # ── 2. switches default OFF ─────────────────────────────────────
        _clear_arm_env(saved)
        sw = tw._arm_switches()
        check("switches: all arms default off",
              sw["A"] is False and sw["B"] is False and sw["C"] is False
              and sw["label"] == "baseline" and sw["liq_mode"] == "", sw)
        check("switches: default data files are the repo files",
              Path(sw["coin_models_file"]) == cm_path
              and Path(sw["liquidity_file"]) == lq_path, sw)

        # One switch turns on only its own arm.
        for key, name in (("A", "TWIN_ARM_A"), ("B", "TWIN_ARM_B"),
                          ("C", "TWIN_ARM_C")):
            _clear_arm_env(saved)
            os.environ[name] = "1"
            sw = tw._arm_switches()
            check(f"switch {name} turns on only arm {key}",
                  {k: sw[k] for k in ("A", "B", "C")}
                  == {k: (k == key) for k in ("A", "B", "C")}, sw)
            if key == "C":
                check("switch C: default liquidity mode is p40",
                      sw["liq_mode"] == "p40", sw)
                os.environ["TWIN_LIQ_MODE"] = "flat2000"
                check("switch C: TWIN_LIQ_MODE override works",
                      tw._arm_switches()["liq_mode"] == "flat2000")
        _clear_arm_env(saved)
        os.environ["TWIN_ARM"] = "ABC"
        sw = tw._arm_switches()
        check("switch TWIN_ARM=ABC turns on A, B and C",
              sw["A"] and sw["B"] and sw["C"] and sw["label"] == "ABC"
              and sw["liq_mode"] == "p40", sw)

        # ── 3. arm A: market-state profile rules ────────────────────────
        base = {"goal": 0.04, "stop": 0.03, "hold": 100.0,
                "size_frac": 0.5, "params": {"mv": 0.04}}
        fake_prof = {reg: dict(base) for reg in (
            "TREND_UP", "CHOP_RANGE", "HIGH_VOL", "RISK_OFF")}
        old_meta = dict(tw._META) if isinstance(getattr(tw, "_META", None), dict) else None
        tw._META = dict(old_meta or {})
        tw._META["market_rules"] = False
        same = tw._apply_arm_market_rules(
            {k: dict(v) for k, v in fake_prof.items()}, base)
        check("arm A off: profiles are not changed",
              same == fake_prof, same)
        tw._META["market_rules"] = True
        out = tw._apply_arm_market_rules(
            {k: dict(v) for k, v in fake_prof.items()}, base)
        check("arm A on: TREND_UP keeps goal/stop, hold 720, mv*0.85",
              abs(out["TREND_UP"]["goal"] - 0.04) < 1e-12
              and abs(out["TREND_UP"]["stop"] - 0.03) < 1e-12
              and out["TREND_UP"]["hold"] == 720
              and abs(out["TREND_UP"]["params"]["mv"] - 0.034) < 1e-12
              and out["TREND_UP"]["regime_sit_out"] is False, out["TREND_UP"])
        check("arm A on: CHOP_RANGE .75/.75, hold 240, mv*1.25, not sit out",
              abs(out["CHOP_RANGE"]["goal"] - 0.03) < 1e-12
              and abs(out["CHOP_RANGE"]["stop"] - 0.0225) < 1e-12
              and out["CHOP_RANGE"]["hold"] == 240
              and abs(out["CHOP_RANGE"]["params"]["mv"] - 0.05) < 1e-12
              and out["CHOP_RANGE"]["regime_sit_out"] is False)
        check("arm A on: HIGH_VOL .80/1.25 (live stop_mult), hold 180, mv*1.50",
              abs(out["HIGH_VOL"]["goal"] - 0.032) < 1e-12
              and abs(out["HIGH_VOL"]["stop"] - 0.0375) < 1e-12
              and out["HIGH_VOL"]["hold"] == 180
              and abs(out["HIGH_VOL"]["params"]["mv"] - 0.06) < 1e-12)
        check("arm A on: RISK_OFF .60/.60, hold 120, mv*1.75, sit out",
              abs(out["RISK_OFF"]["goal"] - 0.024) < 1e-12
              and abs(out["RISK_OFF"]["stop"] - 0.018) < 1e-12
              and out["RISK_OFF"]["hold"] == 120
              and abs(out["RISK_OFF"]["params"]["mv"] - 0.07) < 1e-12
              and out["RISK_OFF"]["regime_sit_out"] is True
              and out["RISK_OFF"]["sit_out"] is True)
        check("arm A keeps non-rule profile fields from the live regime base",
              out["CHOP_RANGE"]["size_frac"] == 0.25
              and out["CHOP_RANGE"].get("phase") == "CONTEST")

        # Learner adjustments apply on top of the arm base (never overwritten).
        lstate = {
            "overwatch": {"state_present": True, "goal_bias_pct": 0.5,
                          "confidence_bias_points": 0.0, "size_mult": 1.0},
            "gate_rules": {"bar_shift": 10.0},
            "mistake_memory": {"contexts_n": 2},
            "combo": {},
        }
        tw._META = {"market_rules": True, "sett": base}
        out_l = tw._apply_arm_market_rules({}, base, lstate)
        check("arm A on: learner goal bias survives on top of the arm base",
              abs(out_l["CHOP_RANGE"]["goal"] - 0.035) < 1e-12
              and abs(out_l["HIGH_VOL"]["goal"] - 0.037) < 1e-12
              and out_l["CHOP_RANGE"]["learner"]["goal_bias_pct"] == 0.5,
              out_l.get("CHOP_RANGE"))
        check("arm A on: learner gate mv shift survives on top of the arm base",
              abs(out_l["CHOP_RANGE"]["params"]["mv"] - 0.045) < 1e-12
              and abs(out_l["HIGH_VOL"]["params"]["mv"] - 0.054) < 1e-12
              and out_l["CHOP_RANGE"]["learner"]["gate_bar_shift"] == 10.0,
              out_l.get("CHOP_RANGE"))
        check("arm A on: HIGH_VOL stop stays live 1.25 with learners on",
              abs(out_l["HIGH_VOL"]["stop"] - 0.0375) < 1e-12,
              out_l.get("HIGH_VOL"))
        tw._META = old_meta if old_meta is not None else {}

        # ── 4. arm B: coin model tag on an opened position ──────────────
        tw._META = {"coin_models": {}, "market_rules": False}
        pos = {"entry_price": 100.0, "setting": {"goal": 0.03, "stop": 0.02,
                                                 "hold": 500}}
        st = {"open": [pos]}
        c = {}
        tw._tag_opened_position(st, tw.CI["BTCUSD"], "CHOP_RANGE", c)
        check("arm B off: opened position setting is unchanged",
              pos["setting"]["goal"] == 0.03 and pos["setting"]["stop"] == 0.02
              and pos["setting"]["hold"] == 500
              and c.get("coin_model_entries") is None
              and "_entry_regime" not in pos, pos)
        tw._META = {"coin_models": models, "market_rules": False}
        pos = {"entry_price": 100.0, "setting": {"goal": 0.03, "stop": 0.02,
                                                 "hold": 500}}
        st = {"open": [pos]}
        c = {}
        tw._tag_opened_position(st, tw.CI["BTCUSD"], "CHOP_RANGE", c)
        m = models["BTCUSD"]
        check("arm B on: model goal/stop/hold replace the setting",
              abs(pos["setting"]["goal"] - m["goal_pct"] / 100.0) < 1e-12
              and abs(pos["setting"]["stop"] - m["stop_pct"] / 100.0) < 1e-12
              and pos["setting"]["hold"] == int(m["hold_min"]), pos["setting"])
        check("arm B on: stop_px follows the coin stop",
              abs(pos["stop_px"] - 100.0 * (1.0 - m["stop_pct"] / 100.0)) < 1e-9
              and c.get("coin_model_entries") == 1, pos.get("stop_px"))
        check("arm B on: entry regime is tagged",
              pos.get("_entry_regime") == "CHOP_RANGE")

        # Arm B per-position: coin base first, learner goal bias on top;
        # the learner mv shift in the entry profile is not overwritten.
        tw._META = {"coin_models": models, "market_rules": False,
                    "learner_state": lstate}
        pos = {"entry_price": 100.0,
               "setting": {"goal": 0.03, "stop": 0.02, "hold": 500,
                           "params": {"mv": 0.045}}}
        st = {"open": [pos]}
        c = {}
        tw._tag_opened_position(st, tw.CI["BTCUSD"], "CHOP_RANGE", c)
        m = models["BTCUSD"]
        check("arm B on: learner goal bias survives on the coin goal",
              abs(pos["setting"]["goal"] -
                  (m["goal_pct"] / 100.0 + 0.005)) < 1e-12
              and abs(pos.get("_learner_goal_bias") - 0.005) < 1e-12,
              pos["setting"])
        check("arm B on: learner mv shift in the entry profile survives",
              abs(pos["setting"]["params"]["mv"] - 0.045) < 1e-12,
              pos["setting"])

        # CLI arm mapping keeps env vars as aliases.
        _clear_arm_env(saved)
        check("_set_arm_choice combo turns on A, B and C",
              tw._set_arm_choice("combo") == "combo"
              and tw._arm_switches()["label"] == "ABC", tw._arm_switches())
        check("_set_arm_choice off clears all arms",
              tw._set_arm_choice("off") == "off"
              and tw._arm_switches()["label"] == "baseline",
              tw._arm_switches())
        _clear_arm_env(saved)

        # Popup entry events use the pick minute and pick record.
        fake_meta = {"N0": 100, "push_records": [
            {"db": "BTCUSD", "ci": 0, "pick_g": 10, "pick_ts": 1000,
             "pick_price": 100.0, "strength": 0.05, "used": "popup_pick",
             "source": "live_popups_pre_hold", "outcome": "unfilled"},
            {"db": "BTCUSD", "ci": 0, "pick_g": 10, "pick_ts": 1000,
             "pick_price": 100.0, "strength": 0.04, "used": "dup",
             "source": "dup", "outcome": "unfilled"},
            {"db": "ETHUSD", "ci": 1, "pick_g": 20, "pick_ts": 1200,
             "pick_price": 200.0, "strength": 0.06, "used": "alert",
             "source": "live_scout_alert_times", "outcome": "pushed"},
        ]}
        pev = tw._popup_events_by_t(fake_meta)
        check("entry popup: events are built at the pick minute",
              sorted(int(k) for k in pev) == [10, 20]
              and pev["10"][0][0] == 0 and pev["20"][0][0] == 1
              and pev["20"][0][1] == 0.06
              and len(pev["10"]) == 1 and pev["10"][0][4] == 1000, pev)

        # ── 5. arm C: liquidity gate blocks below the threshold ────────
        tw._META = {"liq_mode": "flat2000",
                    "liq_roll": tw.np.array([[100.0, 5000.0]], dtype=tw.np.float32),
                    "liq_thr_vec": tw.np.array([2000.0], dtype=tw.np.float32)}
        c = {}
        blocked_low = tw._liq_gate_blocked(0, 0, c, "push")
        blocked_high = tw._liq_gate_blocked(0, 1, c, "push")
        check("arm C on: low dollar volume is blocked and counted",
              blocked_low is True and blocked_high is False
              and c.get("liq_skipped") == 1
              and c.get("liq_skipped_push") == 1, c)
        tw._META = {"liq_mode": ""}
        c2 = {}
        check("arm C off: liquidity gate never blocks",
              tw._liq_gate_blocked(0, 0, c2, "push") is False and not c2)

        # ── 6. arm config is written to the output document ─────────────
        src = (ROOT / "paper_twin_2026_12_29.py").read_text(encoding="utf-8")
        check("twin: output carries experiment_arm and experiment_config",
              '"experiment_arm": _sw_out["label"]' in src
              and '"coin_matrix": bool(_sw_out["B"])' in src)
        check("twin: arm data loads raise when a switch is on with missing data",
              "arm B is on but coin models" in src
              and "arm C is on but liquidity data" in src)
    finally:
        _clear_arm_env(saved)
    print(f"\n{PASS} pass, {FAIL} fail")
    if FAILED:
        print("FAILED:", FAILED)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
