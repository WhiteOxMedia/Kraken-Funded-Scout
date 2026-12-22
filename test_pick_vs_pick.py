"""Tests for paper-only live pick against pick (racer vs champion mover).

Run with the venv python from the scout folder:
    .venv/Scripts/python.exe test_pick_vs_pick.py
All files are isolated in a temp dir. No phone push and no live change.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


TD = tempfile.TemporaryDirectory(prefix="pick_vs_pick_test_")
TP = Path(TD.name)
os.environ["SCOUT_RUNTIME_DIR"] = str(TP)
os.environ["SCOUT_PICK_VS_PICK_LEDGER"] = str(TP / "pick_vs_pick.jsonl")
os.environ["SCOUT_PICK_VS_PICK_SCORE"] = str(TP / "pick_vs_pick_score.json")
os.environ["SCOUT_PICK_VS_PICK_STATE"] = str(TP / "pick_vs_pick_state.json")

import pick_vs_pick as pvp

SETTING = {
    "family": "thrust", "params": {"mins": 24, "mv": 0.025},
    "push_usd": 1.25, "goal": 0.01, "stop": 0.05, "trail": None,
    "hold": 10, "partial": "none", "ladder": "none",
    "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
    "floor_lock": "none", "no_rotate": True,
}
SIZE = 1000.0
state = pvp.load_state()
r = pvp.arm_racer(state, "SOLUSD", signal_ts=100, signal_px=99.0,
                  trigger_px=100.0, strength=0.03, expires_ts=3700,
                  now=100, source="racer_thrust")
c = pvp.arm_champion_mover(
    state, "ETH/USD", signal_ts=100, signal_px=100.0, trigger_px=100.0,
    move_6h=0.022, move_5m=0.0006, direction="up", expires_ts=3700,
    now=100, source="champion_mover_up")
check("racer and champion mover picks pair FIFO as they fire",
      r and c and r.get("pair_id") and r.get("pair_id") == c.get("pair_id")
      and r.get("side") == "racer" and c.get("side") == "champion_mover",
      (r.get("pair_id"), c.get("pair_id")))
check("racer confidence is thrust % and champion mover confidence is 6h %",
      r.get("confidence") == 3.0 and c.get("confidence") == 2.2
      and c.get("direction") == "up"
      and c.get("move_6h_pct") == 2.2 and c.get("move_5m_pct") == 0.06,
      (r.get("confidence"), c.get("confidence"),
       c.get("direction"), c.get("move_6h_pct"), c.get("move_5m_pct")))
same = pvp.arm_champion_mover(
    state, "ETH/USD", signal_ts=100, signal_px=100.0, trigger_px=100.0,
    move_6h=0.022, move_5m=0.0006, direction="up", expires_ts=3700,
    now=101, source="champion_mover_up")
check("same champion mover signal is not armed twice",
      same.get("pick_id") == c.get("pick_id")
      and len(state["records"]) == 2,
      (same.get("pick_id"), len(state["records"])))

# Bar 1: both triggers hit at open/trigger 100.
bars1 = {"SOLUSD": (120, 100.0, 105.0, 99.0, 102.0, 1.0),
         "ETHUSD": (120, 100.0, 105.0, 99.0, 102.0, 1.0)}
pvp.advance(state, bars1, 120, setting=SETTING, size=SIZE, now=120)
check("both sides fill with the same size",
      all(rec.get("entry") == 100.0 and rec.get("size") == SIZE
          for rec in (r, c)),
      [(r.get("entry"), r.get("size")), (c.get("entry"), c.get("size"))])

# Bar 2: racer hits +1% goal; champion mover hits -5% stop.
bars2 = {"SOLUSD": (180, 100.5, 101.5, 100.0, 101.2, 1.0),
         "ETHUSD": (180, 100.0, 100.2, 94.0, 95.0, 1.0)}
pvp.advance(state, bars2, 180, setting=SETTING, size=SIZE, now=180)
score = pvp.save_state(state)
check("both picks close with exit and net",
      r.get("status") == "closed" and c.get("status") == "closed"
      and r.get("exit") == 101.0 and c.get("exit") == 95.0
      and r.get("net") is not None and c.get("net") is not None,
      [(r.get("exit"), r.get("net")), (c.get("exit"), c.get("net"))])
check("racer wins the pair and running score records champion mover side",
      score["pairs_closed"] == 1 and score["racer_wins"] == 1
      and score["champion_mover_wins"] == 0
      and score["champion_mover_picks"] == 1
      and score["leader"] == "racer"
      and score["racer_net"] > score["champion_mover_net"],
      score)
rows = [json.loads(x) for x in
        Path(os.environ["SCOUT_PICK_VS_PICK_LEDGER"]).read_text(
            encoding="utf-8").splitlines() if x.strip()]
required = {"pick_time", "coin", "confidence", "entry", "exit", "net",
            "side", "pair_id"}
check("ledger records pick_time, coin, confidence, entry, exit, net",
      len(rows) == 2 and all(required <= set(x) for x in rows),
      [sorted(x) for x in rows])
check("every pick is paper only, sent false, no phone push",
      all(x.get("sent") is False
          and x.get("phone_push") is False and x.get("paper_only") is True
          for x in rows) and score.get("sent") is False
      and score.get("phone_push") is False and score.get("paper_only") is True,
      [{k: x.get(k) for k in ("sent", "phone_push", "paper_only")}
       for x in rows])

# Fresh pick must ignore catch-up bars older than pick time.
state2 = pvp.load_state(TP / "state2.json")
c2 = pvp.arm_champion_mover(
    state2, "ETH/USD", signal_ts=1000, signal_px=100.0, trigger_px=100.0,
    move_6h=-0.021, move_5m=-0.0007, direction="dip", expires_ts=4600,
    now=1000, source="champion_mover_dip")
old_bar = {"ETHUSD": (120, 100.0, 105.0, 99.0, 102.0, 1.0)}
pvp.advance(state2, old_bar, 120, setting=SETTING, size=SIZE, now=1000)
check("old catch-up bar does not trigger a fresh pick",
      c2.get("status") == "pending" and c2.get("entry") is None
      and c2.get("entry_ts") is None,
      (c2.get("status"), c2.get("entry"), c2.get("entry_ts")))
new_bar = {"ETHUSD": (1020, 100.0, 105.0, 99.0, 102.0, 1.0)}
pvp.advance(state2, new_bar, 1020, setting=SETTING, size=SIZE, now=1020)
check("current bar triggers the fresh pick at its own bar time",
      c2.get("status") == "open" and c2.get("entry") == 100.0
      and c2.get("entry_ts") == 1020,
      (c2.get("status"), c2.get("entry"), c2.get("entry_ts")))

# Legacy scanner champion records must not pair with or score against racer.
state3 = pvp.load_state(TP / "state3.json")
bad = pvp.arm_pick(state3, "champion", pair="POL/USD", confidence=60.0,
                   pick_ts=2000, trigger_px=1.0, expires_ts=5600,
                   source="MOMENTUM", now=2000)
bad.update({"status": "closed", "entry_ts": 1000, "entry": 1.0})
r3 = pvp.arm_racer(state3, "SOLUSD", signal_ts=3000, signal_px=99.0,
                   trigger_px=100.0, strength=0.03, expires_ts=6600,
                   now=3000, source="racer_thrust")
sc3 = pvp.score_state(state3)
check("legacy scanner champion does not pair with a new racer pick",
      r3.get("pair_id") is None and bad.get("pair_id") is None
      and sc3.get("pairs_total") == 0
      and sc3.get("legacy_champion_picks") == 1
      and sc3.get("champion_mover_picks") == 0,
      (r3.get("pair_id"), bad.get("pair_id"), sc3.get("pairs_total"),
       sc3.get("legacy_champion_picks")))

# Dip side arms and records separately.
state4 = pvp.load_state(TP / "state4.json")
r4 = pvp.arm_racer(state4, "XRPUSD", signal_ts=100, signal_px=99.0,
                   trigger_px=100.0, strength=0.03, expires_ts=3700,
                   now=100, source="racer_thrust")
c4 = pvp.arm_champion_mover(
    state4, "XRP/USD", signal_ts=100, signal_px=100.0, trigger_px=100.0,
    move_6h=-0.025, move_5m=-0.0008, direction="dip", expires_ts=3700,
    now=100, source="champion_mover_dip")
check("champion mover dip pick pairs with racer as a separate pick",
      r4.get("pair_id") and r4.get("pair_id") == c4.get("pair_id")
      and c4.get("side") == "champion_mover"
      and c4.get("direction") == "dip",
      (r4.get("pair_id"), c4.get("pair_id"), c4.get("direction")))

print(f"\nRESULT: {PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
