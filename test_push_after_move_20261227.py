"""The pop-up / push split (Dec 27, Anthony).

The local pop-up fires on the pick (watchdog path). The phone push does NOT
fire there: it fires later, when the watched coin is +0.05% (console/config
setting) above the pick price. The push time and the push price are the
contest entry: PnL and the tier stamp count only from the push. A pick that
never reaches the move is an UNFILLED PICK: never pushed, never counted in
the contest book, logged with how far it got. The pop-up -> push gap is
stored per coin and fed into the per-coin timing tally.

Hermetic: temp runtime dir, stubbed popup/journal/push/bridge, no phone.
Run: .venv\\Scripts\\python.exe -X utf8 test_push_after_move_20261227.py
"""
import datetime as dt
import json
import os
import pathlib
import sys
import tempfile
import time

TD = pathlib.Path(tempfile.mkdtemp(prefix="popup_push_split_test_"))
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
os.environ.pop("SCOUT_PUSH_MOVE_PCT", None)
# Hermetic contest-rules switches so this drive tests its own path, not live console state.
_rules_off = TD / "rules_console_state.json"
_rules_off.write_text('{"rule1_cushion_on": false, "rule2_coast_on": false, "rule3_breakeven_on": false, "rule4_streak_on": false, "rule5_filter_on": false, "rule6_one_open_on": false}', encoding="utf-8")
os.environ["SCOUT_CONSOLE_STATE"] = str(_rules_off)
os.environ["SCOUT_RULES6_JOURNAL"] = str(TD / "rules6_journal.jsonl")
os.environ["SCOUT_RULES6_STATE"] = str(TD / "rules6_state.json")
os.environ["SCOUT_RACER_STATE_FILE"] = str(TD / "racer_state.json")

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import background_scanner as b  # noqa: E402

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))


EVENTS = []
PUSHES = []
BRIDGE = []
T0 = time.time()


def fake_popup(title, msg):
    EVENTS.append(("popup", title, msg))


def fake_journal(kind, title, msg, **kw):
    EVENTS.append(("journal", kind, title, msg))


def fake_push(text, wav_path=None, title=None, pair=None, bridge_payload=None,
              watch_row=None, signal_side=None, **kw):
    PUSHES.append({"text": text, "title": title, "pair": pair,
                   "signal_side": signal_side, "watch_row": watch_row})
    _ts = b._now_mst().isoformat()
    return {"ok": True, "confirmed": True, "push_ts": _ts,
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


def read_journal():
    p = pathlib.Path(b._alert_times_path())
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


# ── 1. the +0.05% setting is real and wired ───────────────────────────
check("1.1 default push move is 0.05%",
      abs(b._scout_push_move_pct() - 0.05) < 1e-12, b._scout_push_move_pct())
check("1.2 config carries push_move_pct = 0.05",
      abs(float(__import__("config").TradingConfig().push_move_pct) - 0.05) < 1e-12)
(TD / "console_state.json").write_text('{"push_move_pct": 0.30}', encoding="utf-8")
check("1.3 the console setting (console_state.json) drives it live",
      abs(b._scout_push_move_pct() - 0.30) < 1e-12, b._scout_push_move_pct())
os.environ["SCOUT_PUSH_MOVE_PCT"] = "0.15"
check("1.4 env SCOUT_PUSH_MOVE_PCT overrides it",
      abs(b._scout_push_move_pct() - 0.15) < 1e-12, b._scout_push_move_pct())
os.environ.pop("SCOUT_PUSH_MOVE_PCT", None)
(TD / "console_state.json").unlink()
app_src = (ROOT / "app.py").read_text(encoding="utf-8")
check("1.5 the console UI has the dial (writes console_state push_move_pct)",
      '"push_move_pct"' in app_src and "Buy push move % above the pick" in app_src)

# ── 2. the pick: pop-up fires, phone push does NOT ────────────────────
PAIR = "SOL/USD"
SIZE = 1000.0
PICK = 100.0
EVENTS.clear()
PUSHES.clear()
BRIDGE.clear()
ok = b._hold_buy_popup(PAIR, "BUY NOW - SOL", "BUY SOL\nWHY: breakout",
                       "Buy SOL!", ref_price=PICK, size=SIZE,
                       rules=["BREAKOUT +2.1% move"],
                       bridge_payload={"entry_price": PICK, "stop_loss": 97.0})
pend = b._PENDING_BUY_POPUPS.get(PAIR) or {}
check("2.1 the pick is held with its pop-up time and pick price",
      ok and bool(pend.get("popup_ts")) and pend.get("pick_price") == PICK
      and pend.get("max_pct") == 0.0, pend)
check("2.2 the local pop-up fires on the pick (popup + journal)",
      [e[0] for e in EVENTS] == ["popup", "journal"]
      and EVENTS[0][1] == "BUY NOW - SOL" and EVENTS[0][2] == "BUY SOL\nWHY: breakout",
      EVENTS)
check("2.3 NO phone push at the pick", PUSHES == [], PUSHES)

POPUP_TS = (b._now_mst() - dt.timedelta(seconds=90)).isoformat()
pend["popup_ts"] = POPUP_TS
w = {"entry": PICK, "size": SIZE, "added": POPUP_TS, "high": PICK}
b._save_contest_watch({PAIR: w})

# ── 3. short of the move: watch only, no push, no book change ─────────
act = b._pending_pick_tick(PAIR, w, 100.04)
check("3.1 +0.04% is short of +0.05%: no push, pick stays pending",
      act == "wait" and PUSHES == [] and PAIR in b._PENDING_BUY_POPUPS
      and abs(pend.get("max_pct") - 0.04) < 0.01, (act, pend.get("max_pct")))
act = b._pending_pick_tick(PAIR, w, 100.02)
check("3.2 a lower tick keeps the peak move, still no push",
      act == "wait" and abs(pend.get("max_pct") - 0.04) < 0.01
      and w.get("entry") == PICK and w["added"] == POPUP_TS,
      (act, pend.get("max_pct"), w))

# ── 4. push at the move; push time/price = contest entry ──────────────
PUSH_PX = 100.26                      # +0.26% above the pick
act = b._pending_pick_tick(PAIR, w, PUSH_PX)
check("4.1 at +0.26% (over +0.05%) the phone push fires (once)",
      act == "push" and len(PUSHES) == 1, (act, PUSHES))
p = PUSHES[0] if PUSHES else {}
check("4.2 the push is the Scout Pro BUY push with the same text rules",
      p.get("title") == "Scout Pro" and p.get("signal_side") == "buy"
      and str(p.get("text", "")).splitlines()[0] == "Buy SOL Now"
      and "why:" in str(p.get("text", "")), p)
check("4.3 the hold is consumed and the bridge row lands on confirmation",
      PAIR not in b._PENDING_BUY_POPUPS and len(BRIDGE) == 1
      and BRIDGE[0][1] == w.get("push_ts"), BRIDGE)
check("4.4 the contest entry is the push price and the push time",
      abs(float(w.get("entry")) - PUSH_PX) < 1e-9
      and w.get("added") == w.get("push_ts") and w.get("push_ts") != POPUP_TS
      and abs(float(w.get("high")) - PUSH_PX) < 1e-9, w)
check("4.5 contest PnL counts from the push price, not the pick price",
      b._net_pnl_usd(PICK, PUSH_PX, SIZE, PAIR) > 1.0
      and b._net_pnl_usd(w["entry"], PUSH_PX, SIZE, PAIR) <= 0.0,
      (b._net_pnl_usd(PICK, PUSH_PX, SIZE, PAIR),
       b._net_pnl_usd(w["entry"], PUSH_PX, SIZE, PAIR)))
gap = w.get("popup_push_gap_s")
check("4.6 pop-up time and push time are both recorded with the gap (s)",
      w.get("popup_ts") == POPUP_TS and w.get("push_ts")
      and gap is not None and 88.0 <= float(gap) <= 95.0, w)
rows = read_journal()
last = rows[-1] if rows else {}
check("4.7 the pick journal records the pushed pick and its gap per coin",
      last.get("outcome") == "pushed" and last.get("coin") == "SOL"
      and last.get("popup_ts") == POPUP_TS
      and last.get("push_ts") == w.get("push_ts")
      and last.get("popup_to_push_s") == gap
      and abs(float(last.get("push_price")) - PUSH_PX) < 1e-9, last)
tf = b._timing_fields(w, w["entry"], PAIR)
check("4.8 the closed row will carry pop-up, push and gap",
      tf.get("popup_ts") == POPUP_TS and tf.get("push_ts") == w.get("push_ts")
      and tf.get("popup_to_push_s") == gap
      and tf.get("signal_ts") == w.get("push_ts"), tf)

# ── 5. the tier stamp counts from the push time ───────────────────────
bar_usd = b._scout_push_usd()
live_up = PUSH_PX * 1.01              # +1% above the push price
stamp = b._scout_pro_profit_stamp(w, PAIR, live_up)
check("5.1 the tier PnL trigger fires from the push entry and the push clock",
      bool(stamp) and float(stamp.get("profit_pnl_usd") or 0) >= bar_usd
      and float(stamp.get("profit_min") if stamp.get("profit_min") is not None
                else 99) < 0.5, (stamp, bar_usd))
check("5.2 after the push the pick hook steps aside: the watchdog runs exits as normal",
      b._pending_pick_tick(PAIR, w, live_up) is None
      and not w.get("pick_pending"), w.get("pick_pending"))

# ── 6. the console move setting moves the push trigger ────────────────
PAIR2 = "ETH/USD"
PICK2 = 50.0
b._PENDING_BUY_POPUPS.clear()
EVENTS.clear()
PUSHES.clear()
os.environ["SCOUT_PUSH_MOVE_PCT"] = "0.15"
b._hold_buy_popup(PAIR2, "BUY NOW - ETH", "BUY ETH", None, ref_price=PICK2, size=500.0)
w2 = {"entry": PICK2, "size": 500.0, "added": b._PENDING_BUY_POPUPS[PAIR2]["popup_ts"],
      "high": PICK2}
act = b._pending_pick_tick(PAIR2, w2, PICK2 * 1.0020)    # +0.20% >= 0.15%
check("6.1 with the setting at 0.15% a +0.20% move pushes",
      act == "push" and len(PUSHES) == 1, (act, len(PUSHES)))
os.environ.pop("SCOUT_PUSH_MOVE_PCT", None)

# ── 7. unfilled pick: never pushed, never counted, logged with peak ────
PAIR3 = "LTC/USD"
PICK3 = 80.0
b._PENDING_BUY_POPUPS.clear()
EVENTS.clear()
PUSHES.clear()
BRIDGE.clear()
b._hold_buy_popup(PAIR3, "BUY NOW - LTC", "BUY LTC", None, ref_price=PICK3, size=600.0)
pend3 = b._PENDING_BUY_POPUPS[PAIR3]
w3 = {"entry": PICK3, "size": 600.0, "added": pend3["popup_ts"], "high": PICK3}
b._save_contest_watch({PAIR3: w3})
act1 = b._pending_pick_tick(PAIR3, w3, PICK3 * 1.0002)
act2 = b._pending_pick_tick(PAIR3, w3, PICK3 * 1.0004)   # peak +0.04%
check("7.1 short ticks never push (0.02%, 0.04%)",
      act1 == "wait" and act2 == "wait" and PUSHES == []
      and abs(pend3.get("max_pct") - 0.04) < 0.01, (act1, act2, pend3.get("max_pct")))
pend3["epoch"] = time.time() - b._PENDING_BUY_TTL_S - 5
act3 = b._pending_pick_tick(PAIR3, w3, PICK3 * 1.0004)
check("7.2 the expired pick is dropped as unfilled — no push",
      act3 == "expired" and PAIR3 not in b._PENDING_BUY_POPUPS and PUSHES == [],
      (act3, PUSHES))
check("7.3 its watch row is removed: never counted in the contest book",
      PAIR3 not in b._load_contest_watch()
      and (b._TRADE_OPEN.get("BUY:LTC") or {}).get("pushed") is False
      and bool((b._TRADE_OPEN.get("BUY:LTC") or {}).get("buy_dropped")),
      (b._load_contest_watch().keys(), b._TRADE_OPEN.get("BUY:LTC")))
j = read_journal()
unf = [r for r in j if r.get("outcome") == "unfilled" and r.get("pair") == PAIR3]
check("7.4 the unfilled pick is logged with how far it got (peak % and needed %)",
      bool(unf) and abs(float(unf[-1].get("max_move_pct")) - 0.04) < 0.01
      and abs(float(unf[-1].get("needed_pct")) - 0.05) < 1e-9
      and unf[-1].get("coin") == "LTC", unf)
hist = [h for h in b._PENDING_BUY_HISTORY if h.get("pair") == PAIR3]
check("7.5 the hold history says fired False with the peak move",
      bool(hist) and hist[-1].get("fired") is False
      and abs(float(hist[-1].get("max_move_pct") or 0.0) - 0.04) < 0.01, hist)

# ── 8. the gap feeds the per-coin timing tally ────────────────────────
try:
    from timing_audit import timing_tally as tt
    stats = tt.popup_to_push_stats(j)
    sol = stats.get("SOL") or {}
    ltc = stats.get("LTC") or {}
    check("8.1 per-coin gap stats: SOL mean/median gap and 1 push",
          sol.get("pushed") == 1 and sol.get("gap_s_mean") == gap
          and sol.get("gap_s_median") == gap, sol)
    check("8.2 per-coin tally counts LTC's unfilled pick and its peak move",
          ltc.get("unfilled") == 1 and ltc.get("pushed") == 0
          and abs(float(ltc.get("unfilled_peak_pct_mean") or 0) - 0.04) < 0.01,
          ltc)
    tt_src = (ROOT / "timing_audit" / "timing_tally.py").read_text(encoding="utf-8")
    check("8.3 the tally writes popup_to_push per coin (by_coin + top-level)",
          'by_coin[_c]["popup_to_push"]' in tt_src
          and '"popup_to_push_by_coin": popup_to_push_by_coin' in tt_src)
except Exception as exc:  # pragma: no cover
    check("8.0 timing_tally import", False, repr(exc))

# ── 9. existing rules kept ────────────────────────────────────────────
check("9.1 a SELL title is still never held (an exit cannot wait on a move)",
      not b._hold_buy_popup("OTHER/USD", "SELL OTHER NOW — GET OUT", "x", None))
_bar_fn = b._scout_push_usd
b._scout_push_usd = lambda: 0.0
_no_bar_hold = not b._hold_buy_popup("TH/USD", "BUY TH NOW", "x", None)
b._scout_push_usd = _bar_fn
check("9.2 the old tier hold gate is untouched (bar 0 disables the hold)",
      _no_bar_hold)
src_scanner = (ROOT / "background_scanner.py").read_text(encoding="utf-8")
fire_src = src_scanner[src_scanner.index("def _fire_pending_buy"):
                       src_scanner.index("def _drop_held_buy")]
check("9.3 _fire_pending_buy no longer shows the pop-up (pop-up lives on the pick)",
      "_popup_box(" not in fire_src and "popup_journal(" not in fire_src)
hold_src = src_scanner[src_scanner.index("def _hold_buy_popup"):
                       src_scanner.index("def _scout_pro_profit_stamp")]
check("9.4 the pick path shows the pop-up and never calls the push",
      "_popup_box(title, message)" in hold_src
      and "popup_journal(" in hold_src and "_push_to_phone" not in hold_src)
check("9.5 the paper push rule is untouched (paper records sent:false, no push)",
      "paper_not_pushed" in (ROOT / "paper_books.py").read_text(encoding="utf-8"))

fails = [n for n, okv in CHECKS if not okv]
print()
if fails:
    print(f"RESULT: {len(CHECKS) - len(fails)} passed, {len(fails)} FAILED -> {fails}")
    raise SystemExit(1)
print(f"RESULT: {len(CHECKS)} passed, 0 failed")
