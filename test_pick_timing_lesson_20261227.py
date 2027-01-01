"""The pick timing lesson (Dec 27, Anthony).

The pop-up is the pick, the push at +push_move_pct is the entry, the gap is
the lesson. Per coin from scout_alert_times.jsonl (via timing_tally.py):

  * unfilled picks count as "picker was early" (never a contest loss,
    no PnL, no fee),
  * a coin with many unfilled picks waits longer before its pop-up and
    must move a little more before its push,
  * a coin with too few decided picks falls back to the base dial,
  * the twist is bounded (wait 0..120 s, move x0.80..x1.20), written to
    the state file for the console and logged.

Hermetic: temp runtime dir, stubbed popup/journal/push/bridge, no phone.
Run: .venv\\Scripts\\python.exe -X utf8 test_pick_timing_lesson_20261227.py
"""
import json
import os
import pathlib
import sys
import tempfile
import time

TD = pathlib.Path(tempfile.mkdtemp(prefix="pick_timing_lesson_test_"))
os.environ["SCOUT_RUNTIME_DIR"] = str(TD)
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(TD / "push_results.jsonl")
os.environ["SCOUT_PUSH_SENT_FILE"] = str(TD / "push_sent.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(TD / "trade_ids.json")
os.environ["SCOUT_NOTICES_FILE"] = str(TD / "notices.jsonl")
os.environ["SCOUT_POPUPS_FILE"] = str(TD / "popups.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(TD / "ledger.jsonl")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(TD / "contest_watch.json")
os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"] = str(TD / "q.jsonl")
os.environ["SCOUT_PENDING_BUYS_FILE"] = str(TD / "pending.json")
os.environ["SCOUT_ALERT_TIMES_FILE"] = str(TD / "alert_times.jsonl")
os.environ["SCOUT_PICK_TIMING_TALLY"] = str(TD / "tally.json")
os.environ["SCOUT_PICK_TIMING_STATE"] = str(TD / "pick_timing_state.json")
# Hermetic contest-rules switches so this drive tests its own path, not live console state.
_rules_off = TD / "rules_console_state.json"
_rules_off.write_text('{"rule1_cushion_on": false, "rule2_coast_on": false, "rule3_breakeven_on": false, "rule4_streak_on": false, "rule5_filter_on": false, "rule6_one_open_on": false}', encoding="utf-8")
os.environ["SCOUT_CONSOLE_STATE"] = str(_rules_off)
os.environ["SCOUT_RULES6_JOURNAL"] = str(TD / "rules6_journal.jsonl")
os.environ["SCOUT_RULES6_STATE"] = str(TD / "rules6_state.json")
os.environ["SCOUT_RACER_STATE_FILE"] = str(TD / "racer_state.json")
os.environ.pop("SCOUT_PUSH_MOVE_PCT", None)

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import background_scanner as b  # noqa: E402
from timing_audit import timing_tally as tt  # noqa: E402

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))


EVENTS = []
PUSHES = []
BRIDGE = []


def fake_popup(title, msg):
    EVENTS.append(("popup", title, msg))


def fake_journal(kind, title, msg, **kw):
    EVENTS.append(("journal", kind, title, msg))


def fake_push(text, wav_path=None, title=None, pair=None, bridge_payload=None,
              watch_row=None, signal_side=None, **kw):
    PUSHES.append({"text": text, "title": title, "pair": pair})
    return {"ok": True, "confirmed": True, "push_ts": b._now_mst().isoformat(),
            "trade_key": "tk-test", "delivery": "sent"}


def fake_bridge(pair, payload, push_ts, trade_key):
    BRIDGE.append((pair, push_ts, trade_key))
    return "sig-1"


b._popup_box = fake_popup
b.popup_journal = fake_journal
b._push_to_phone = fake_push
b._write_confirmed_buy_bridge = fake_bridge
b.quiet_notice = lambda *a, **k: None
b._PENDING_BUY_POPUPS.clear()
b._PENDING_BUY_HISTORY.clear()


def journal_rows():
    p = pathlib.Path(b._alert_times_path())
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def write_tally(stats):
    tt.ALERT_TIMES_PATH = pathlib.Path(b._alert_times_path())
    plan = tt.pick_timing_plan(stats)
    doc = {"by_coin": {}, "popup_to_push_by_coin": stats,
           "pick_timing_by_coin": plan}
    for c, s in stats.items():
        doc["by_coin"][c] = {"popup_to_push": s, "pick_timing": plan.get(c)}
    pathlib.Path(os.environ["SCOUT_PICK_TIMING_TALLY"]).write_text(
        json.dumps(doc), encoding="utf-8")
    b._PICK_TIMING_TALLY_CACHE.update({"mtime": None, "doc": {}})
    return plan


def state_doc():
    p = pathlib.Path(os.environ["SCOUT_PICK_TIMING_STATE"])
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def reset():
    EVENTS.clear()
    PUSHES.clear()
    BRIDGE.clear()
    b._PENDING_BUY_POPUPS.clear()


# ── 1. the per-coin score from the pick journal ────────────────────────
rows = []
for i in range(8):
    rows.append({"outcome": "unfilled", "pair": "EARLY/USD", "coin": "EARLY",
                 "popup_ts": "2026-12-27T01:00:00-07:00",
                 "unfilled_ts": "2026-12-27T07:00:00-07:00",
                 "popup_to_unfilled_s": 21600.0, "max_move_pct": 0.10 + 0.01 * i,
                 "needed_pct": 0.25, "reason": "no move"})
for i in range(2):
    rows.append({"outcome": "pushed", "pair": "EARLY/USD", "coin": "EARLY",
                 "popup_ts": "2026-12-27T01:00:00-07:00",
                 "push_ts": "2026-12-27T01:03:00-07:00",
                 "popup_to_push_s": 120.0 + 60.0 * i, "push_move_pct": 0.25})
rows.append({"outcome": "unfilled", "pair": "SMALL/USD", "coin": "SMALL",
             "max_move_pct": 0.05, "needed_pct": 0.25, "reason": "no move"})
rows.append({"outcome": "unfilled", "pair": "SMALL/USD", "coin": "SMALL",
             "max_move_pct": 0.07, "needed_pct": 0.25, "reason": "no move"})
with pathlib.Path(b._alert_times_path()).open("w", encoding="utf-8") as fh:
    for r in rows:
        fh.write(json.dumps(r) + "\n")

stats = tt.popup_to_push_stats(rows)
early_s = stats.get("EARLY") or {}
check("1.1 per-coin gap mean/median and unfilled share from the journal",
      early_s.get("pushed") == 2 and early_s.get("unfilled") == 8
      and abs(early_s.get("gap_s_mean") - 150.0) < 0.01
      and abs(early_s.get("gap_s_median") - 150.0) < 0.01
      and early_s.get("gap_s_p25") is not None and early_s.get("gap_s_p75") is not None
      and abs(early_s.get("unfilled_share") - 0.8) < 0.001, early_s)
plan = write_tally(stats)
ep = plan.get("EARLY") or {}
sp = plan.get("SMALL") or {}
check("1.2 an early-picker coin gets a pop-up wait and a higher push move",
      ep.get("picker_early") is True and ep.get("neutral") is False
      and ep.get("pick_wait_s", 0) > 0 and ep.get("move_mult", 1.0) > 1.0,
      ep)
check("1.3 small counts fall back to the base (neutral)",
      sp.get("neutral") is True and sp.get("pick_wait_s") == 0
      and sp.get("move_mult") == 1.0, sp)
check("1.4 the twist is bounded (wait <= 120 s, move x0.80..x1.20)",
      0 < ep.get("pick_wait_s", 0) <= tt.PICK_WAIT_MAX_S
      and 1.0 < ep.get("move_mult", 1.0) <= 1.0 + tt.PICK_MOVE_NUDGE, ep)
tally_src = (ROOT / "timing_audit" / "timing_tally.py").read_text(encoding="utf-8")
check("1.5 timing_tally writes pick_timing_by_coin + per-coin pick_timing",
      '"pick_timing_by_coin": pick_timing_by_coin' in tally_src
      and 'by_coin[_c]["pick_timing"]' in tally_src)

# ── 2. the live pick decision changes for the early-picker coin ────────
base = b._scout_push_move_pct()
pt_early = b._pick_timing_for("EARLY/USD")
check("2.1 the applied plan for EARLY is above the base dial",
      abs(float(pt_early.get("push_move_pct")) - base * float(ep["move_mult"])) < 1e-6
      and pt_early.get("push_move_pct") > base
      and pt_early.get("pick_wait_s") == ep.get("pick_wait_s"), pt_early)

reset()
b._hold_buy_popup("EARLY/USD", "BUY NOW - EARLY", "BUY EARLY\nWHY: breakout",
                  None, ref_price=100.0, size=1000.0)
pend = b._PENDING_BUY_POPUPS.get("EARLY/USD") or {}
check("2.2 the pick's pop-up WAITS for the learned pick_wait_s (no pop-up yet)",
      pend.get("popup_shown") is False and pend.get("popup_wait_s") == ep.get("pick_wait_s")
      and EVENTS == [] and PUSHES == [], (pend.get("popup_shown"), EVENTS))
check("2.3 the hold carries the coined push move",
      abs(float(pend.get("push_move_pct")) - float(pt_early["push_move_pct"])) < 1e-9
      and float(pend.get("push_move_pct")) > base, pend.get("push_move_pct"))
w = {"entry": 100.0, "size": 1000.0, "added": pend["popup_ts"], "high": 100.0}
b._save_contest_watch({"EARLY/USD": w})
check("2.4 no push before the pop-up has shown (even at +0.40%)",
      b._pending_pick_tick("EARLY/USD", w, 100.40) == "wait"
      and PUSHES == [] and b._PENDING_BUY_POPUPS["EARLY/USD"]["popup_shown"] is False,
      PUSHES)
pend["popup_due_ts"] = time.time() - 1.0
act = b._pending_pick_tick("EARLY/USD", w, 100.0)
check("2.5 once the wait is spent the watchdog shows the pop-up (once, no push)",
      act == "wait" and pend.get("popup_shown") is True
      and [e[0] for e in EVENTS] == ["popup", "journal"] and PUSHES == [],
      (act, EVENTS))
check("2.6 the pop-up time is the shown time, later than the arm time",
      pend.get("popup_ts") != pend.get("armed_at"), pend.get("popup_ts"))
_mid_pct = (base + float(pend["push_move_pct"])) / 2.0
act = b._pending_pick_tick("EARLY/USD", w, 100.0 * (1.0 + _mid_pct / 100.0))
check("2.7 between base and the coined move the early coin does NOT push",
      act == "wait" and PUSHES == [] and base < _mid_pct < float(pend["push_move_pct"]),
      (act, _mid_pct, pend["push_move_pct"]))
act = b._pending_pick_tick("EARLY/USD", w, 100.29)   # well above the coined move
check("2.8 at +0.29% the early coin pushes at its coined move",
      act == "push" and len(PUSHES) == 1
      and abs(float(w.get("entry")) - 100.29) < 1e-9, (act, len(PUSHES)))
j = journal_rows()
last = j[-1] if j else {}
check("2.9 the journal records the applied needed move",
      last.get("outcome") == "pushed" and last.get("coin") == "EARLY"
      and abs(float(last.get("needed_pct")) - float(pend["push_move_pct"])) < 1e-9, last)

# ── 3. small counts use the base dial: live decision unchanged ─────────
pt_small = b._pick_timing_for("SMALL/USD")
check("3.1 SMALL falls back to the base push move and no pop-up wait",
      pt_small.get("neutral") is True and pt_small.get("push_move_pct") == base
      and pt_small.get("pick_wait_s") == 0, pt_small)
reset()
b._hold_buy_popup("SMALL/USD", "BUY NOW - SMALL", "BUY SMALL\nWHY: breakout",
                  None, ref_price=50.0, size=1000.0)
pend_s = b._PENDING_BUY_POPUPS.get("SMALL/USD") or {}
check("3.2 the small-count pick shows its pop-up at once",
      pend_s.get("popup_shown") is True and [e[0] for e in EVENTS] == ["popup", "journal"],
      EVENTS)
w_s = {"entry": 50.0, "size": 1000.0, "added": pend_s["popup_ts"], "high": 50.0}
b._save_contest_watch({"SMALL/USD": w_s})
act = b._pending_pick_tick("SMALL/USD", w_s, 50.13)   # +0.26% >= base 0.05%
check("3.3 the small-count coin still pushes above the base move",
      act == "push" and len(PUSHES) == 1, (act, len(PUSHES)))

# ── 4. an unfilled pick is "picker early", never a contest loss ────────
reset()
b._hold_buy_popup("EARLY/USD", "BUY NOW - EARLY", "BUY EARLY", None,
                  ref_price=100.0, size=1000.0)
pend_u = b._PENDING_BUY_POPUPS["EARLY/USD"]
pend_u["popup_due_ts"] = time.time() - 1.0
pend_u["epoch"] = time.time() - b._PENDING_BUY_TTL_S - 5
w_u = {"entry": 100.0, "size": 1000.0, "added": pend_u["popup_ts"], "high": 100.0}
b._save_contest_watch({"EARLY/USD": w_u})
act = b._pending_pick_tick("EARLY/USD", w_u, 100.02)
check("4.1 the expired pick is unfilled: no push, row removed from the book",
      act == "expired" and PUSHES == [] and "EARLY/USD" not in b._load_contest_watch()
      and "EARLY/USD" not in b._PENDING_BUY_POPUPS, (act, PUSHES))
unf = [r for r in journal_rows()
       if r.get("outcome") == "unfilled"
       and abs(float(r.get("max_move_pct") or 0.0) - 0.02) < 0.005]
check("4.2 the unfilled row carries no PnL, no fee (picker early only)",
      bool(unf) and not any(k in unf[-1] for k in
                            ("pnl", "net_pnl_usd", "fee", "pnl_usd", "result_usd"))
      and unf[-1].get("reason"), unf[-1] if unf else None)
ledger = pathlib.Path(os.environ["SCOUT_TRADE_LEDGER_FILE"])
check("4.3 no trade ledger entry was written for the unfilled pick",
      (not ledger.exists()) or ledger.read_text(encoding="utf-8").strip() == "",
      ledger.read_text(encoding="utf-8")[:200] if ledger.exists() else "")
check("4.4 the hold history says fired False, not a loss",
      any(h.get("pair") == "EARLY/USD" and h.get("fired") is False
          for h in b._PENDING_BUY_HISTORY), b._PENDING_BUY_HISTORY[-2:])

# ── 5. visibility: state file + log + clamps ───────────────────────────
sd = state_doc()
rec = (sd.get("by_coin") or {}).get("EARLY") or {}
check("5.1 the applied per-coin timing is in the state file for the console",
      rec.get("push_move_pct") is not None
      and float(rec.get("push_move_pct")) > base
      and rec.get("pick_wait_s") == ep.get("pick_wait_s")
      and rec.get("unfilled_share") == 0.8 and rec.get("applied_ts"), rec)
src_s = (ROOT / "background_scanner.py").read_text(encoding="utf-8")
hold_src = src_s[src_s.index("def _hold_buy_popup"):src_s.index("def _scout_pro_profit_stamp")]
tick_src = src_s[src_s.index("def _pending_pick_tick"):src_s.index("def _push_to_phone_sided")]
check("5.2 the score is wired into the live pick path (hold + pending tick)",
      "_pick_timing_for(pair)" in hold_src and "_pick_timing_note(pair, _pt_plan)" in hold_src
      and "_show_deferred_pick_popup(pair, pend)" in tick_src
      and "pend.get(\"push_move_pct\")" in tick_src)
app_src = (ROOT / "app.py").read_text(encoding="utf-8")
check("5.3 the console shows the applied per-coin pick timing",
      "Per-coin pick timing (learned)" in app_src
      and "scout_pick_timing_state.json" in app_src)
bad = dict(stats)
bad["EARLY"] = dict(early_s, gap_s_median=600.0)
bad_plan = write_tally(bad)
b._PICK_TIMING_TALLY_CACHE.update({"mtime": None, "doc": {}})
doc = json.loads(pathlib.Path(os.environ["SCOUT_PICK_TIMING_TALLY"]).read_text(encoding="utf-8"))
doc["pick_timing_by_coin"]["EARLY"]["move_mult"] = 5.0
doc["pick_timing_by_coin"]["EARLY"]["pick_wait_s"] = 9999
doc["pick_timing_by_coin"]["EARLY"]["neutral"] = False
pathlib.Path(os.environ["SCOUT_PICK_TIMING_TALLY"]).write_text(json.dumps(doc), encoding="utf-8")
b._PICK_TIMING_TALLY_CACHE.update({"mtime": None, "doc": {}})
cl = b._pick_timing_for("EARLY/USD")
check("5.4 the scanner clamps the twist: move x1.20 max, wait 120 s max",
      abs(cl.get("move_mult") - 1.2) < 1e-9 and cl.get("pick_wait_s") == 120
      and abs(float(cl.get("push_move_pct")) - round(base * 1.2, 4)) < 1e-9, cl)

# ── 6. the push split stays as it is ───────────────────────────────────
fire_src = src_s[src_s.index("def _fire_pending_buy"):src_s.index("def _drop_held_buy")]
check("6.1 the push still fires only from the pending tick at the move (no pop-up there)",
      "_popup_box(" not in fire_src and "popup_journal(" not in fire_src
      and "_write_confirmed_buy_bridge(pair, pend.get(\"bridge_payload\")" in fire_src)
check("6.2 a SELL title is still never held",
      not b._hold_buy_popup("OTHER/USD", "SELL OTHER NOW — GET OUT", "x", None))
reset()
b._hold_buy_popup("SMALL/USD", "BUY NOW - SMALL", "BUY SMALL", None,
                  ref_price=20.0, size=1000.0)
pend_l = b._PENDING_BUY_POPUPS["SMALL/USD"]
for _k in ("popup_shown", "popup_wait_s", "popup_due_ts"):
    pend_l.pop(_k, None)                 # a hold saved before this change
EVENTS.clear()
PUSHES.clear()
BRIDGE.clear()
w_l = {"entry": 20.0, "size": 1000.0, "added": pend_l["popup_ts"], "high": 20.0}
b._save_contest_watch({"SMALL/USD": w_l})
act = b._pending_pick_tick("SMALL/USD", w_l, 20.06)
check("6.3 a restored old-format hold never re-shows its pop-up; push at base works",
      EVENTS == [] and act == "push" and len(PUSHES) == 1, (EVENTS, act, len(PUSHES)))

fails = [n for n, okv in CHECKS if not okv]
print()
if fails:
    print(f"RESULT: {len(CHECKS) - len(fails)} passed, {len(fails)} FAILED -> {fails}")
    raise SystemExit(1)
print(f"RESULT: {len(CHECKS)} passed, 0 failed")
