"""Focused tests for the Dec 21 daily health, paper books, AVAX matrix,
goal-watch matrix wiring, and tidebar freshness jobs."""
from __future__ import annotations

import ast
import json
import os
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


TD = tempfile.TemporaryDirectory(prefix="five_jobs_test_")
TP = Path(TD.name)

# 1. Daily health check: PASS/WARN/FAIL rows, fail message names part,
#    warnings ride in the same message, and phone push is once per day.
import daily_health_check as d

tmp_root = TP / "root"
tmp_bot = TP / "bot"
tmp_sandbox = TP / "sandbox"
(tmp_root / "logs").mkdir(parents=True)
tmp_bot.mkdir()
tmp_sandbox.mkdir()
(tmp_root / "_tidebarweekly.json").write_text('{"ok": true}', encoding="utf-8")
(tmp_bot / "plan_settings.json").write_text(
    json.dumps({"sleeves": {"1000": {"plan_id": "x"}}}), encoding="utf-8")
(tmp_sandbox / "family_rel_paper_books.py").write_text(
    'BOOKS = {"family_rel2_ethusd": {}}\n', encoding="utf-8")
(tmp_sandbox / "watch_list_paper_books.py").write_text(
    'BOOKS = {"watchpath_ondo_p050_w60_c40": {}}\n', encoding="utf-8")
(tmp_sandbox / "watch_list_avax_dip_forward.py").write_text(
    'BOOK_KEY = "watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion"\n',
    encoding="utf-8")
(tmp_sandbox / "watch_list_fast_zec_sui_near_forward.py").write_text(
    'BOOK_KEY = "watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180"\n',
    encoding="utf-8")
(tmp_sandbox / "watch_list_fast_zec_forward.py").write_text(
    'BOOK_KEY = "watchpath_fast_zec_w24_x2p5_g1p5_s1_h180"\n',
    encoding="utf-8")
(tmp_sandbox / "watch_list_funded100k_forward.py").write_text(
    'BOOK_KEY = "watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180"\n',
    encoding="utf-8")
(tmp_sandbox / "wide_forward_books.json").write_text(
    json.dumps({"wide_fake_book": {}}), encoding="utf-8")
(tmp_sandbox / "champion_mover_forward_books.json").write_text(
    json.dumps({"champ_fake_book": {}}), encoding="utf-8")
for name in d.paper_book_expected(tmp_sandbox):
    (tmp_sandbox / name).write_text("{}", encoding="utf-8")
old_sbx = d.SANDBOX
d.SANDBOX = tmp_sandbox
try:
    good_rep = {"processes": [("scanner", True, "alive")],
                "ledgers": [("state.json", True, "parses")],
                "healthy": True}
    parts = d.build_parts(report=good_rep, root=tmp_root, bot_dir=tmp_bot)
    check("1.1 healthy report gives all PASS parts",
          parts and all(p["status"] == "PASS" for p in parts),
          [(p["part"], p["status"]) for p in parts])
    check("1.2 overall PASS when no WARN/FAIL",
          d.overall_for(parts) == "PASS", d.overall_for(parts))
    bad_rep = {"processes": [("scanner", True, "alive"),
                             ("bot", False, "dead")],
               "ledgers": [("state.json", True, "parses")],
               "healthy": False}
    parts_bad = d.build_parts(report=bad_rep, root=tmp_root,
                              bot_dir=tmp_bot)
    msg = d.result_message({"overall": "FAIL", "date": "2026-12-21",
                            "checked_at": "08:05", "parts": [
                                {"part": "process:bot", "status": "FAIL",
                                 "detail": "dead"},
                                {"part": "data:tidebar_weekly",
                                 "status": "WARN", "detail": "9 days old"},
                                {"part": "process:scanner", "status": "PASS",
                                 "detail": "alive"}]})
    check("1.3 fail message names the failed part", "process:bot" in msg, msg)
    check("1.4 warning rides in the same fail message",
          "data:tidebar_weekly" in msg and "WARN" in msg, msg)
    check("1.5 PASS message says all good",
          "All good" in d.result_message({
              "overall": "PASS", "date": "2026-12-21",
              "checked_at": "08:05",
              "parts": [{"part": "process:scanner", "status": "PASS"}]}))
    push_calls = []

    def fake_push(text, prio, topic_override, record_file):
        push_calls.append((text, prio, topic_override, record_file))
        return {"ok": True, "sent": True, "title": "Scout Pro",
                "kind": "health", "attempt": "daily_health"}

    res1 = d.run_once(result_path=TP / "health.json",
                      state_path=TP / "health_state.json",
                      report=good_rep, push_fn=fake_push,
                      root=tmp_root, bot_dir=tmp_bot)
    res2 = d.run_once(result_path=TP / "health.json",
                      state_path=TP / "health_state.json",
                      report=good_rep, push_fn=fake_push,
                      root=tmp_root, bot_dir=tmp_bot)
    check("1.6 first run sends one Scout Pro push", len(push_calls) == 1
          and res1["sent"] is True and res1["push"]["title"] == "Scout Pro",
          (len(push_calls), res1.get("sent")))
    check("1.7 second run same day skips the push",
          len(push_calls) == 1 and res2["sent"] is False
          and res2["push"].get("skipped") == "already_pushed_today",
          res2.get("push"))
    res3 = d.run_once(result_path=TP / "health_fail.json",
                      state_path=TP / "health_fail_state.json",
                      simulate_fail="scanner", no_push=True,
                      report=good_rep, root=tmp_root, bot_dir=tmp_bot)
    check("1.8 simulated FAIL with no-push records sent:false",
          res3["overall"] == "FAIL" and res3["sent"] is False
          and any(p["part"] == "simulated:scanner"
                  and p["status"] == "FAIL" for p in res3["parts"]),
          (res3["overall"], res3["sent"]))
    check("1.9 result file has PASS/WARN/FAIL rows and read_only flag",
          res1["read_only"] is True and "counts" in res1
          and (TP / "health.json").exists())
finally:
    d.SANDBOX = old_sbx

# 1b. Job table wiring.
jobs = json.loads((BASE / "ops" / "scout_jobs.json").read_text(
    encoding="utf-8"))["jobs"]
jh = jobs.get("daily_health_check") or {}
check("1.10 daily_health_check is in the Scout job list and enabled",
      jh.get("enabled") is True and jh.get("script") == "daily_health_check.py"
      and "--loop" in (jh.get("args") or []), jh)

# 2. AVAX matrix entry carries the exact discovery numbers.
matrix_path = BASE.parent / "scout_sandbox" / "coin_prediction_models.json"
if not matrix_path.is_file():
    matrix_path = BASE / "sandbox" / "coin_prediction_models.json"
matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
avax_all = (matrix.get("models") or {}).get("AVAXUSD") or []
if isinstance(avax_all, dict):
    avax_all = [avax_all]
avax = [m for m in avax_all
        if m.get("status") == "proven_contest_setup"]
check("2.1 AVAXUSD proven model exists in the prediction matrix",
      len(avax) == 1, len(avax_all))
if avax:
    a = avax[0]
    par = a.get("params") or {}
    check("2.2 AVAX has W15 X2.5% pullback 0.25X goal 12% hold 90m + cushion",
          par.get("window_min") == 15 and par.get("entry_move_pct") == 2.5
          and par.get("pullback_frac") == 0.25
          and par.get("goal_pct") == 12.0 and par.get("hold_min") == 90
          and a.get("goal_pct") == 12.0
          and a.get("cushion_line_usd") == 990.0
          and a.get("full_slot_usd") == 1000.0
          and a.get("half_slot_usd") == 500.0, par)
    check("2.3 AVAX records tune 0.73%, test 1.12% on 19 trades",
          abs((a.get("source_tune") or {}).get("net_pct", 0) - 0.7291) < 1e-6
          and (a.get("source_tune") or {}).get("n") == 29
          and abs((a.get("source_test") or {}).get("net_pct", 0) - 1.1175) < 1e-6
          and (a.get("source_test") or {}).get("trades") == 19,
          (a.get("source_tune"), a.get("source_test")))
    check("2.4 AVAX records 4/4 quarters and all four sizes",
          a.get("quarters_pay") == "4 of 4"
          and a.get("passes_at_all_four_sizes") is True
          and set(a.get("passed_sizes") or []) == {"1k", "10k", "25k", "100k"},
          (a.get("quarters_pay"), a.get("passed_sizes")))
    check("2.5 AVAX is the proven contest setup with date 2026-12-21",
          a.get("proven_for") == "contest" and a.get("proven_at") == "2026-12-21"
          and a.get("status") == "proven_contest_setup",
          (a.get("status"), a.get("proven_at")))

# 3. Goal watch reads the matrix per coin and keeps rotation fallback.
import background_scanner as bs
bs.PREDICTION_MODELS_FILE = matrix_path
bs._matrix_goal_cache.update(key=None, goals={})
g_avax = bs._operative_goal_pct(None, "AVAX/USD")
g_eth = bs._operative_goal_pct(None, "ETH/USD")
g_btc = bs._operative_goal_pct(None, "BTC/USD")
check("3.1 active proven goal outranks edge note: AVAX 12.0",
      abs(g_avax - 12.0) < 1e-9, g_avax)
check("3.2 active goal outranks edge note: ETH 2.0, BTC 12.0",
      abs(g_eth - 2.0) < 1e-9 and abs(g_btc - 12.0) < 1e-9,
      (g_eth, g_btc))
check("3.3 matrix goal path is rotation-aware and matrix-backed",
      "_prediction_matrix_goal_pct" in
      (BASE / "background_scanner.py").read_text(encoding="utf-8")
      and "_rotation_window" in
      (BASE / "background_scanner.py").read_text(encoding="utf-8"))
check("3.4 open/unknown coin keeps the rotation engine fallback",
      bs._window_goal_pct("NOSUCH/USD") is not None
      and 1.0 <= bs._window_goal_pct("NOSUCH/USD") <= 3.0,
      bs._window_goal_pct("NOSUCH/USD"))
check("3.5 edge-note fallback goals: ZEC 1.5, HYPE 1.5, TRX 3.0; SUI active 3.0",
      abs(bs._operative_goal_pct(None, "ZEC/USD") - 1.5) < 1e-9
      and abs(bs._operative_goal_pct(None, "SUI/USD") - 3.0) < 1e-9
      and abs(bs._operative_goal_pct(None, "HYPE/USD") - 1.5) < 1e-9
      and abs(bs._operative_goal_pct(None, "TRX/USD") - 3.0) < 1e-9,
      (bs._operative_goal_pct(None, "ZEC/USD"),
       bs._operative_goal_pct(None, "SUI/USD"),
       bs._operative_goal_pct(None, "HYPE/USD"),
       bs._operative_goal_pct(None, "TRX/USD")))
check("3.6 coin with no tested setup keeps the keeper active model goal",
      abs(bs._operative_goal_pct(None, "ONDO/USD") - 3.0) < 1e-9,
      bs._operative_goal_pct(None, "ONDO/USD"))

# 4. Console panel helpers read the result file and all 17 tallies.
src = (BASE / "app.py").read_text(encoding="utf-8")
tree = ast.parse(src)
wanted = {"_daily_health_result_path", "_daily_health_check_lines",
          "_sandbox_dir", "_paper_books_lines"}
ns = {"json": json, "os": os, "Path": Path,
      "__file__": str(BASE / "app.py")}
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in wanted:
        exec(compile(ast.get_source_segment(src, node),
                     "<app>", "exec"), ns)
health_lines = ns["_daily_health_check_lines"](TP / "health.json")
check("4.1 health panel reads the result file",
      any("OVERALL" in ln and "PASS" in ln for ln in health_lines)
      and any("process:scanner" in ln for ln in health_lines),
      health_lines[:3])
panel_sandbox = TP / "panel_sandbox"
panel_sandbox.mkdir(exist_ok=True)
_panel_keys = [
    ("family_rel2_ethusd", "ETHUSD"),
    ("watchpath_ondo_p050_w60_c40", "ONDOUSD"),
    ("watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180", "ZECUSD"),
    ("watchpath_fast_zec_w24_x2p5_g1p5_s1_h180", "ZECUSD"),
    ("watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180", "ZECUSD"),
    ("watchpath_avax_dip_w15_x2p5_p0p625_g12_s2_h90_cushion", "AVAXUSD"),
    ("watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90", "AVAXUSD"),
    ("watchpath_wide_avax_hump_p010_w90_rule_c40", "AVAXUSD"),
    ("watchpath_champ_xrp_up_3pct_0p5pct_racer_exits", "XRPUSD"),
    ("watchpath_sol_p100_w120_notrail", "SOLUSD"),
] + [(f"watchpath_filler_{i}", "SOLUSD") for i in range(1, 8)]
for _key, _coin in _panel_keys:
    (panel_sandbox / f"paper_forward_{_key}_tally.json").write_text(
        json.dumps({"book": _key, "coins": [_coin], "balance": 1000.0,
                    "closed_trades": 3, "win_rate": 0.5,
                    "setting": {"window": 15}, "status": "paper_forward"}),
        encoding="utf-8")
_old_sbx_env = os.environ.get("SCOUT_SANDBOX")
os.environ["SCOUT_SANDBOX"] = str(panel_sandbox)
try:
    book_lines = ns["_paper_books_lines"]()
finally:
    if _old_sbx_env is None:
        os.environ.pop("SCOUT_SANDBOX", None)
    else:
        os.environ["SCOUT_SANDBOX"] = _old_sbx_env
check("4.2 paper panel reads all 17 paper book tallies",
      book_lines and "17 paper forward books" in book_lines[0]
      and sum(1 for x in book_lines if "<b>" in x) == 17,
      book_lines[0] if book_lines else "")
check("4.3 paper panel includes key, coin, settings, balance, trades, WR, "
      "open and pass status",
      any("family_rel2_ethusd" in x and "ETHUSD" in x
          and "bal $" in x and "closed " in x and "WR " in x
          and "open " in x and "pass " in x for x in book_lines)
      and any("settings:" in x for x in book_lines)
      and any("watchpath_ondo_p050_w60_c40" in x for x in book_lines),
      book_lines[1] if len(book_lines) > 1 else "")
check("4.4 both panels are wired into the console MASTER render",
      "_render_daily_health_check()" in src
      and "_render_paper_books()" in src)
check("4.5 fast ZEC/SUI/NEAR book is in the paper panel with its coins",
      any("watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180" in x
          and "ZECUSD" in x for x in book_lines),
      [x for x in book_lines
       if "watchpath_fast_zec_sui_near" in x][:1])
check("4.6 fast ZEC-alone book is in the paper panel with ZECUSD",
      any("watchpath_fast_zec_w24_x2p5_g1p5_s1_h180" in x
          and "ZECUSD" in x for x in book_lines),
      [x for x in book_lines
       if "watchpath_fast_zec_w" in x][:1])
check("4.7 funded $100k 10-slot book is in the paper panel with its coins",
      any("watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180" in x
          and "ZECUSD" in x for x in book_lines),
      [x for x in book_lines if "funded100k" in x][:1])

# 5. Tide bar files are fresh.
import time
tb_mtime = (BASE / "_tidebarweekly.json").stat().st_mtime
age_h = (time.time() - tb_mtime) / 3600.0
check("5.1 _tidebarweekly.json was regenerated today", age_h < 2.0,
      f"{age_h:.2f}h old")
check("5.2 _tidebarweekly.txt exists and is fresh",
      (BASE / "_tidebarweekly.txt").exists()
      and (time.time() - (BASE / "_tidebarweekly.txt").stat().st_mtime)
      / 3600.0 < 2.0)

print(f"\n{PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
