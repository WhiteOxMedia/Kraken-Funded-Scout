"""Verify the applied ID 71 live rule, lock hash, push text and raw timing."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, "C:/Users/owner/Workspace/kraken_scout")
import racer_live as rl

SANDBOX_CFG = Path("racer_config.json")
LIVE_CFG = Path("C:/Users/owner/Workspace/kraken_scout/racer_config.json")
MST = ZoneInfo("America/Denver")


def setting_hash(setting):
    raw = json.dumps(setting or {}, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def main():
    for p in (SANDBOX_CFG, LIVE_CFG):
        cfg = json.loads(p.read_text(encoding="utf-8"))
        s = cfg["active_setting"]
        lock = cfg["live_rule_lock"]
        h = setting_hash(s)
        assert lock["locked"] is True, p
        assert lock["setting_sha256"] == h, (p, lock["setting_sha256"], h)
        assert s["goal"] == 0.008, (p, s["goal"])
        assert s["params"] == {"mins": 24, "mv": 0.025}, p
        assert s["stop"] == 0.05 and s["hold"] == 720, p
        assert s["partial"] == "half1" and s["ladder"] == "3step", p
        assert s["gate"] == "none" and s["floor_lock"] == "none", p
        assert s["no_rotate"] is True, p
        assert s["risk_mode"] == "percent" and s["risk_value"] == 0.05, p
        assert "coin_rule" not in s and "trail" not in s or s["trail"] is None, p
        print(f"OK {p.name}: hash={h} goal={s['goal']} locked={lock['locked']}")
    s_cfg = json.loads(SANDBOX_CFG.read_text(encoding="utf-8"))
    l_cfg = json.loads(LIVE_CFG.read_text(encoding="utf-8"))
    assert s_cfg["active_setting"] == l_cfg["active_setting"]
    assert s_cfg["live_rule_lock"] == l_cfg["live_rule_lock"]
    # racer_live uses the raw params from active_setting, never racer_coin_timing.
    src = Path("C:/Users/owner/Workspace/kraken_scout/racer_live.py").read_text(encoding="utf-8")
    assert "racer_coin_timing" not in src, "racer_live must not read auto coin timing"
    assert 'prev_close = _close_at(con, pair, int(ts_b) - mins * 60)' in src
    setting = l_cfg["active_setting"]
    tier = l_cfg["tiers"]["1k"]
    now = datetime(2026, 12, 16, 10, 0, tzinfo=MST)
    reasons = ("THRUST — +2.7% move over 24 min (rule +2.5%) on any of the 13 "
               "coins · spread 0.080% (about $0.80 on this size)")
    full = rl.format_buy_push("SOLUSD", 54.41, 996.46, 49.82, 996.46,
                              "1k", tier, setting, reasons,
                              full_plan=True, now=now)
    low = full.lower()
    assert full.splitlines()[0].startswith("Buy SOL Now"), full
    assert "goal +0.8%" in low, full
    assert "get out by 22:00 mst (720 min)" in low, full
    assert "risk 5% per trade = $49.82" in full, full
    assert "half at +1%: sell 50% of position = $498.23" in low, full
    assert "stop: -5%" in low and "hold limit: 720 min" in low, full
    assert "goal: +0.8%" in low and "sell 100% of what is left" in low, full
    assert "gate: none" in low and "no rotation" in low, full
    print("\n--- FIRST BUY PUSH ---\n" + full)
    short = rl.format_buy_push("SOLUSD", 54.41, 996.46, 49.82, 996.46,
                               "1k", tier, setting, reasons,
                               full_plan=False, now=now)
    assert "full plan" not in short.lower() and "goal +0.8%" in short.lower()
    print("\n--- LATER BUY PUSH ---\n" + short)
    steps = rl.plan_steps(setting)
    half = rl.format_sell_step_push("SOLUSD", 54.41, 996.46, "step", steps[0], 1.0, last_px=54.95)
    assert "SELL SOL NOW" in half and "HALF AT +1%" in half and "$498.23" in half
    goal = rl.format_sell_step_push("SOLUSD", 54.41, 996.46, "goal", None, 1.0,
                                    last_px=54.86, reason="the +0.8% goal was hit",
                                    goal=0.008)
    assert "SELL SOL NOW" in goal and "GOAL HIT (+0.8%)" in goal, goal
    assert "Sell 100% of what is left = $996.46" in goal, goal
    assert "100% of your remaining position ($996.46)" in goal, goal
    print("\n--- GOAL SELL PUSH ---\n" + goal)
    # Goal exit path: a bar that reaches +0.8% queues a 100% goal sell.
    st = {"push_queue": [], "open": []}
    pos = {
        "pair": "SOLUSD", "coin": "SOL", "entry_ts": 1000,
        "entry_price": 100.0, "notional": 996.46, "remaining_frac": 1.0,
        "steps_done": [], "plan": steps,
    }
    st["open"] = [pos]
    bar = (1060, 100.0, 100.9, 99.9, 100.8, 10.0)
    rl._advance_open(st, setting, {"SOLUSD": bar}, 1060, 100000.0)
    assert not st["open"], st
    assert pos["close_kind"] == "goal", pos
    assert len(st["push_queue"]) == 1, st["push_queue"]
    q = st["push_queue"][0]["text"]
    assert "GOAL HIT (+0.8%)" in q and "Sell 100% of what is left = $996.46" in q, q
    print("\nPASS goal exit: +0.8% bar closes position and queues 100% sell")
    print("\nPASS live rule 71, lock hash, push text and raw entry timing")


if __name__ == "__main__":
    main()
