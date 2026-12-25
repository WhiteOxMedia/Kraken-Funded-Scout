"""Focused tests for the per-coin best tested setup wiring (2026-12-23).

Proves:
 1. The live prediction matrix gives each coin its own best tested setup
    (edge_only_note entries included) with best entry, best exit, pass rate
    and median days.
 2. The Goal watch uses that setup's best exit goal; the Trend watch uses
    the setup numbers in its real trend/exit decision (trend_mod, exit_mod).
 3. When a coin's model entry changes, the watch changes its choice.
 4. A coin with no tested setup falls back cleanly to the keeper rule.
 5. Every setup number drives a decision, not display only.

Run: .venv\\Scripts\\python.exe -X utf8 test_coin_setup_watch_20261223.py
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


TD = tempfile.TemporaryDirectory(prefix="coin_setup_test_")
TP = Path(TD.name)

# Redirect the live state reads into the temp dir before importing the watch.
import meta_layers as ml
ml.ROOT = TP
ml.STATE_FILE = TP / "meta_layers_state.json"
import carve_out as _co_drive
_co_drive.compute_carve_out = lambda *a, **k: {
    "readable": True,
    "mods": {"fleet_mod": 1.0, "book_mod": 1.0, "tide_mod": 1.0,
             "vol_mod": 1.0, "rot_mod": 1.0}}

import tri_watch as tw
tw.STATE_FILE = TP / "tri_watch_state.json"
tw.ROOT = TP
import coin_setup as cs
import background_scanner as bs

bs.PREDICTION_MODELS_FILE = cs.MODELS_FILE
bs._matrix_goal_cache.update(key=None, goals={})
NOW = tw._now_mst()

# ── 1. live matrix: each coin's own best tested setup ───────────────
cs.clear_cache()
zec = cs.best_setup("ZEC/USD")
sui = cs.best_setup("SUI/USD")
hype = cs.best_setup("HYPE/USD")
trx = cs.best_setup("TRX/USD")
uni = cs.best_setup("UNI/USD")
check("1.1 ZEC best setup is keeper fast: 21/72, +$2,065.03, median 5.1007 d",
      zec and zec["best_entry"]["setup"] == "keeper fast"
      and zec["passes"] == 21 and zec["starts"] == 72
      and abs(zec["net_usd"] - 2065.03) < 1e-6
      and abs((zec["median_days"] or 0) - 5.1007) < 1e-3
      and zec["best_exit"]["goal_pct"] == 1.5
      and zec["best_exit"]["stop_pct"] == 1.0
      and zec["best_exit"]["hold_min"] == 180, zec)
check("1.2 SUI best setup is keeper fast: 24/72, +$245.42",
      sui and sui["best_entry"]["setup"] == "keeper fast"
      and sui["passes"] == 24 and abs(sui["net_usd"] - 245.42) < 1e-6
      and abs(sui["pass_rate"] - 24 / 72) < 1e-3, sui)
check("1.3 HYPE best setup is resistance flip: 22/72, +$780.21",
      hype and hype["best_entry"]["setup"] == "resistance flip"
      and hype["passes"] == 22 and abs(hype["net_usd"] - 780.21) < 1e-6,
      hype)
check("1.4 TRX best setup is resistance flip: 26/72, +$356.47, goal 3.0%",
      trx and trx["passes"] == 26
      and abs(trx["net_usd"] - 356.47) < 1e-6
      and trx["best_exit"]["goal_pct"] == 3.0, trx)
check("1.5 UNI best setup is the 44/72 John Wick topdown note",
      uni and uni["passes"] == 44 and "john" in str(uni["best_entry"]["setup"]).lower(),
      uni)
check("1.6 coins with no tested setup return None (ONDO, unknown)",
      cs.best_setup("ONDO/USD") is None
      and cs.best_setup("NOSUCH/USD") is None)

g_zec = bs._operative_goal_pct(None, "ZEC/USD")
g_sui = bs._operative_goal_pct(None, "SUI/USD")
g_hype = bs._operative_goal_pct(None, "HYPE/USD")
g_trx = bs._operative_goal_pct(None, "TRX/USD")
g_uni = bs._operative_goal_pct(None, "UNI/USD")
g_ondo = bs._operative_goal_pct(None, "ONDO/USD")
g_non = bs._window_goal_pct("NOSUCH/USD")
g_avax = bs._operative_goal_pct(None, "AVAX/USD")
g_btc = bs._operative_goal_pct(None, "BTC/USD")
check("1.7 active/proven goal outranks edge note: AVAX 12.0, BTC 12.0",
      abs(g_avax - 12.0) < 1e-9 and abs(g_btc - 12.0) < 1e-9,
      (g_avax, g_btc))
check("1.7b edge-note fallback goals: ZEC 1.5, HYPE 1.5, TRX 3.0; SUI active 3.0",
      abs(g_zec - 1.5) < 1e-9 and abs(g_sui - 3.0) < 1e-9
      and abs(g_hype - 1.5) < 1e-9 and abs(g_trx - 3.0) < 1e-9,
      (g_zec, g_sui, g_hype, g_trx))
check("1.8 Goal fallback: UNI active/keeper goal 2.0",
      abs(g_uni - 2.0) < 1e-9, g_uni)
check("1.9 Goal fallback: no tested setup keeps keeper active/engine goal",
      abs(g_ondo - 3.0) < 1e-9 and 1.0 <= g_non <= 3.0,
      (g_ondo, g_non))
bs_src = (BASE / "background_scanner.py").read_text(encoding="utf-8")
tw_src = (BASE / "tri_watch.py").read_text(encoding="utf-8")
check("1.10 both watches call the shared coin_setup reader",
      "coin_setup" in bs_src and "best_goal_pct" in bs_src
      and "coin_setup" in tw_src and "setup_trend_mod" in tw_src
      and "best_setup" in tw_src)

# ── 2. synthetic candles + matrix: the watch changes its choice ─────
def _write_db(pair, closes, highs=None):
    db = TP / "ohlcv_cache.db"
    cc = sqlite3.connect(db)
    cc.execute("CREATE TABLE IF NOT EXISTS ohlcv ("
               " pair TEXT NOT NULL, ts INTEGER NOT NULL,"
               " open REAL, high REAL, low REAL, close REAL, volume REAL,"
               " PRIMARY KEY (pair, ts))")
    cc.execute("DELETE FROM ohlcv WHERE pair=?", (pair,))
    t0 = 1758000000000
    rows = []
    for i, cl in enumerate(closes):
        hi = (highs[i] if highs else cl * 1.001)
        rows.append((pair, t0 + i * 3600_000, cl * 0.999, hi,
                     cl * 0.998, cl, 10.0 + i))
    cc.executemany("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?)", rows)
    cc.commit()
    cc.close()


TURN_TOP = 100.0 * (1.0 + 0.005 * 39)
_drops = [0.001 + 0.0003 * k for k in range(20)]
ROLLED = ([100.0 * (1.0 + 0.005 * i) for i in range(40)]
          + [TURN_TOP * math.prod(1.0 - d for d in _drops[:i + 1])
             for i in range(20)])
HIGH_ROLLED = ([c * 1.003 for c in ROLLED[:40]]
               + [c * 1.004 for c in ROLLED[40:]])
_write_db("TST/USD", ROLLED, HIGH_ROLLED)

MODEL_PATH = TP / "matrix_live.json"


def _write_models(models):
    doc = {"paper_only": True, "sent": False, "phone_push": False,
           "models": models}
    MODEL_PATH.write_text(json.dumps(doc), encoding="utf-8")
    # make each write a visibly newer file for the mtime cache
    st = MODEL_PATH.stat()
    os.utime(MODEL_PATH, (st.st_atime + 1, st.st_mtime + 1))
    cs.MODELS_FILE = MODEL_PATH
    bs.PREDICTION_MODELS_FILE = MODEL_PATH
    bs._matrix_goal_cache.update(key=None, goals={})


def _entry_a():
    return {
        "model_id": "tst_row1_combo_edge_note", "coin": "TSTUSD",
        "status": "edge_only_note", "active_rule": False,
        "family": "anthony_combo_row1", "pattern": "combo", "candle": "1m",
        "params": {
            "entries": [
                "a keeper fast: +2.5% 1m close move over 24m, watch, $0.10 push within 180m, buy push price",
                "b resistance flip: 15m two-touch level, flip close >0.1% above, retest holds, buy break of retest high"],
            "shared_exit": "goal +1.5%, stop -1.0%, hold 180 one-minute bars"},
        "record": {"whole_year": {
            "starts": 72, "passes": 24, "median_days": 10.0,
            "net_usd": 245.42, "win_rate_pct": 45.3, "trades": 100,
            "floor_touches": 40,
            "setup_breakdown": {
                "keeper": {"trades": 30, "net_usd": 542.7,
                           "win_rate_pct": 49.3},
                "resistance": {"trades": 70, "net_usd": -227.25,
                               "win_rate_pct": 44.0}}}}}


def _entry_b():
    return {
        "model_id": "tst_resistance_edge_note", "coin": "TSTUSD",
        "status": "edge_only_note", "active_rule": False,
        "family": "anthony_combo_row1", "pattern": "combo", "candle": "1m",
        "params": {
            "entries": [
                "a keeper fast: +2.5% 1m close move over 24m, watch, $0.10 push within 180m, buy push price",
                "b resistance flip: 15m two-touch level, flip close >0.1% above, retest holds, buy break of retest high"],
            "shared_exit": "goal +2.5%, stop -0.8%, hold 90 one-minute bars"},
        "record": {"whole_year": {
            "starts": 72, "passes": 36, "median_days": 30.0,
            "net_usd": 500.0, "win_rate_pct": 50.0, "trades": 120,
            "floor_touches": 30,
            "setup_breakdown": {
                "keeper": {"trades": 40, "net_usd": 100.0,
                           "win_rate_pct": 44.0},
                "resistance": {"trades": 80, "net_usd": 900.0,
                               "win_rate_pct": 52.0}}}}}


# baseline: no tested setup -> keeper trend and keeper goal
_write_models({})
base_goal = bs._window_goal_pct("TST/USD")
tr_base = tw.trend_read("TST/USD", NOW)
es_base = tw.exit_state("TST/USD", 1.2, NOW)
check("2.1 no tested setup: goal stays on the 1-3% keeper band",
      1.0 <= base_goal <= 3.0, base_goal)
check("2.2 no tested setup: Trend watch keeps the candle-only read",
      tr_base.get("readable") and "setup" not in tr_base
      and tr_base.get("trend_mod") is not None, tr_base.get("trend_mod"))
check("2.3 the rollover candle series reads a real exit pressure",
      (es_base.get("exit_mod") or 0) > 0, es_base.get("exit_mod"))

# entry A: keeper fast, 24/72, median 10d, goal 1.5%
_write_models({"TSTUSD": [_entry_a()]})
s_a = cs.best_setup("TST/USD")
check("2.4 entry A read: keeper fast 24/72, median 10 d, goal 1.5%",
      s_a and s_a["best_entry"]["setup"] == "keeper fast"
      and s_a["best_entry"]["mode"] == "momentum"
      and s_a["passes"] == 24 and s_a["pass_rate"] == round(24 / 72, 4)
      and s_a["median_days"] == 10.0
      and s_a["best_exit"]["goal_pct"] == 1.5
      and s_a["best_exit"]["stop_pct"] == 1.0
      and s_a["best_exit"]["hold_min"] == 180, s_a)
goal_a = bs._operative_goal_pct(None, "TST/USD")
tr_a = tw.trend_read("TST/USD", NOW)
es_a = tw.exit_state("TST/USD", 1.2, NOW)
check("2.5 Goal watch changes to entry A's best exit goal 1.5",
      abs(goal_a - 1.5) < 1e-9, goal_a)
check("2.6 Trend watch uses entry A's numbers in trend_mod and exit_mod",
      tr_a.get("setup") and tr_a.get("setup_mod") != 1.0
      and tr_a.get("trend_mod") != tr_base.get("trend_mod")
      and es_a.get("setup") is not None
      and es_a.get("exit_mod") != es_base.get("exit_mod"),
      (tr_base.get("trend_mod"), tr_a.get("trend_mod"),
       tr_a.get("setup_mod"), es_base.get("exit_mod"),
       es_a.get("exit_mod")))

# entry B: resistance flip, 36/72, median 30d, goal 2.5%
_write_models({"TSTUSD": [_entry_b()]})
s_b = cs.best_setup("TST/USD")
goal_b = bs._operative_goal_pct(None, "TST/USD")
tr_b = tw.trend_read("TST/USD", NOW)
es_b = tw.exit_state("TST/USD", 1.2, NOW)
check("2.7 model entry change moves the setup, goal, trend and exit choice",
      s_b and s_b["model_id"] == "tst_resistance_edge_note"
      and s_b["best_entry"]["setup"] == "resistance flip"
      and abs(goal_b - 2.5) < 1e-9
      and tr_b.get("trend_mod") != tr_a.get("trend_mod")
      and es_b.get("exit_mod") != es_a.get("exit_mod"),
      (s_b and s_b["model_id"], goal_b, tr_a.get("trend_mod"),
       tr_b.get("trend_mod")))

# a decoy with fewer passes must not win over the 36/72 entry
decoy = _entry_a()
decoy["model_id"] = "tst_low_passes_edge_note"
decoy["record"]["whole_year"]["passes"] = 10
decoy["record"]["whole_year"]["net_usd"] = 9999.0
decoy["params"]["shared_exit"] = "goal +4.0%, stop -1.0%, hold 180 one-minute bars"
_write_models({"TSTUSD": [decoy, _entry_b()]})
s_best = cs.best_setup("TST/USD")
check("2.8 best setup is the coin's highest-pass tested setup, not the decoy",
      s_best and s_best["model_id"] == "tst_resistance_edge_note"
      and abs(bs._operative_goal_pct(None, "TST/USD") - 2.5) < 1e-9,
      s_best and s_best["model_id"])

# each setup number drives a decision (pass rate, median days, best entry)
base_set = dict(s_b)
m_base, _ = tw.setup_trend_mod(base_set, "downtrend")
m_passes, _ = tw.setup_trend_mod(dict(base_set, passes=24), "downtrend")
m_passes2, _ = tw.setup_trend_mod(dict(base_set, passes=10), "downtrend")
m_med, _ = tw.setup_trend_mod(dict(base_set, median_days=5.0), "downtrend")
m_entry, _ = tw.setup_trend_mod(
    dict(base_set, best_entry={"setup": "keeper fast", "mode": "momentum"}),
    "downtrend")
check("2.9 pass rate changes the TrendMod decision",
      m_base > m_passes > m_passes2, (m_base, m_passes, m_passes2))
check("2.10 median days changes the TrendMod decision",
      m_med != m_base, (m_base, m_med))
check("2.11 best entry mode changes the TrendMod decision",
      m_entry != m_base, (m_base, m_entry))
check("2.12 best exit changes the Goal decision",
      abs(goal_a - 1.5) < 1e-9 and abs(goal_b - 2.5) < 1e-9,
      (goal_a, goal_b))

# removing tested setup falls back cleanly to the keeper rule
_write_models({})
tr_after = tw.trend_read("TST/USD", NOW)
es_after = tw.exit_state("TST/USD", 1.2, NOW)
goal_after = bs._window_goal_pct("TST/USD")
check("2.13 removing the tested setup restores the keeper goal and trend",
      abs(goal_after - base_goal) < 1e-9 and 1.0 <= goal_after <= 3.0
      and tr_after.get("trend_mod") == tr_base.get("trend_mod")
      and es_after.get("exit_mod") == es_base.get("exit_mod")
      and "setup" not in tr_after,
      (goal_after, tr_after.get("trend_mod"), tr_base.get("trend_mod")))

# a coin with an active model but no tested setup uses the active model goal
_write_models({"FALLUSD": [{"model_id": "fall_keep",
                            "status": "paper_forward",
                            "goal_pct": 2.4}]})
check("2.14 no tested setup -> keeper active model goal, no setup in trend",
      cs.best_setup("FALL/USD") is None
      and abs(bs._operative_goal_pct(None, "FALL/USD") - 2.4) < 1e-9
      and "setup" not in tw.trend_read("FALL/USD", NOW))

# proven/active model goal outranks the edge note for the Goal watch
prv_active = {"model_id": "prv_active_keep",
              "status": "proven_contest_setup", "goal_pct": 12.0}
prv_edge = _entry_a()
prv_edge["model_id"] = "prv_edge_note"
prv_edge["coin"] = "PRVUSD"
_write_models({"PRVUSD": [prv_active, prv_edge]})
check("2.15 proven active 12.0 beats edge note 1.5 for goal; edge stays in matrix",
      abs(bs._operative_goal_pct(None, "PRV/USD") - 12.0) < 1e-9
      and cs.best_setup("PRV/USD") is not None
      and cs.best_setup("PRV/USD")["best_exit"]["goal_pct"] == 1.5,
      (bs._operative_goal_pct(None, "PRV/USD"),
       (cs.best_setup("PRV/USD") or {}).get("best_exit")))

print(f"\n{PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
