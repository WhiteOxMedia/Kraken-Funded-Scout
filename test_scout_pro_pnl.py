"""The Scout Pro +$1.00 timing bar — hold, stamp, delivery, ledger fields.

Rule (user, Nov 25): a BUY is tracked the moment its signal fires, but its
popup and its phone push wait until that coin's REAL net PnL — the same
dollars apply_pnl books into the balance — reaches +$1.00. The crossing is
the second timestamp, and it is the entry time the balance tracker and the
console use, so the ledger can measure signal -> profitable latency.

Run: .venv\\Scripts\\python.exe -X utf8 test_scout_pro_pnl.py
"""
import datetime as dt
import json
import logging
import os
import pathlib
import tempfile
import time

# Isolate runtime stores so this test never touches live Scout files.
_TD = pathlib.Path(tempfile.mkdtemp(prefix="scout_pro_pnl_test_"))
os.environ["SCOUT_RUNTIME_DIR"] = str(_TD)
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(_TD / "push_results.jsonl")
os.environ["SCOUT_PUSH_SENT_FILE"] = str(_TD / "push_sent.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(_TD / "trade_ids.json")
os.environ["SCOUT_NOTICES_FILE"] = str(_TD / "scout_notices.jsonl")
os.environ["SCOUT_POPUPS_FILE"] = str(_TD / "popups.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(_TD / "scout_trade_ledger.jsonl")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(_TD / "contest_watch.json")
os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"] = str(_TD / "scout_push_qualifications.jsonl")
os.environ["SCOUT_PENDING_BUYS_FILE"] = str(_TD / "scout_pending_buys.json")

import background_scanner as bg

FAILED = []
PASSED = 0


def check(name, ok, detail=None):
    global PASSED
    print(("PASS  " if ok else "FAIL  ") + name)
    if ok:
        PASSED += 1
    else:
        FAILED.append(name)
        if detail is not None:
            print("       ", detail)


# ── stubs: no popup window, no phone, no ledger writes ─────────────────
SENT = []
bg._popup_box = lambda t, m: SENT.append(("popup", t, m))
bg.popup_journal = lambda k, t, m: SENT.append(("journal", k, t, m))
bg._push_to_phone = lambda text, wav_path=None, title=None: SENT.append(
    ("push", title, text))

PAIR = "TESTONLY/USD"          # no measured spread -> the 0.08% fallback
ENTRY, SIZE = 1.0, 100.0
NOW = bg._now_mst()
SIGNAL = (NOW - dt.timedelta(minutes=12)).isoformat()


def row():
    return {"pair": PAIR, "entry": ENTRY, "size": SIZE, "added": SIGNAL}


# ── 1. the bar itself ──────────────────────────────────────────────────
bar_usd = bg._scout_push_usd()
below = 1.0 + 0.0005                   # net is below the tier push figure
check("1. a row below the tier figure is not stamped",
      bg._net_pnl_usd(ENTRY, below, SIZE, PAIR) < bar_usd
      and bg._scout_pro_profit_stamp(row(), PAIR, below) is None,
      (bg._net_pnl_usd(ENTRY, below, SIZE, PAIR), bar_usd))

w = row()
stamp = bg._scout_pro_profit_stamp(w, PAIR, 1.011)
check("2. reaching the tier figure stamps the crossing with the real PnL",
      bool(stamp) and w["profit_ts"] == stamp["profit_ts"]
      and w["profit_pnl_usd"] >= bar_usd, (stamp, w))
check("3. the latency from the signal stamp rides with it",
      stamp and 11.5 <= (stamp.get("profit_min") or 0) <= 12.5, stamp)
check("4. the stamp latches — one crossing per entry",
      bg._scout_pro_profit_stamp(w, PAIR, 1.04) is None)
check("5. an unpriceable row is skipped, never guessed",
      bg._scout_pro_profit_stamp({"entry": None, "size": 0}, PAIR, 1.0) is None)

# ── 2. the hold ────────────────────────────────────────────────────────
bg._PENDING_BUY_POPUPS.clear()
SENT.clear()
_held_ok = bg._hold_buy_popup(PAIR, "BUY TESTONLY NOW — 92% SURE", "why...", None)
check("6. a BUY popup is held for the bar",
      _held_ok and PAIR in bg._PENDING_BUY_POPUPS, bg._PENDING_BUY_POPUPS)
check("6b. the local pop-up fires on the pick — no phone push there (Dec 27)",
      [s[0] for s in SENT] == ["popup", "journal"] and SENT[0][2] == "why..."
      and bool(bg._PENDING_BUY_POPUPS[PAIR].get("popup_ts")),
      SENT)
check("7. a held popup keeps its payload and signal stamp",
      bg._PENDING_BUY_POPUPS[PAIR]["title"].startswith("BUY TESTONLY")
      and bool(bg._PENDING_BUY_POPUPS[PAIR]["ts"]))
check("8. a SELL title is never held (an exit cannot wait on PnL)",
      not bg._hold_buy_popup("OTHER/USD", "SELL OTHER NOW — GET OUT", "x", None))
check("9. a call with no tracked pair is not held",
      not bg._hold_buy_popup("", "BUY NOTHING NOW", "x", None))
_before_fn = bg._scout_push_usd
bg._scout_push_usd = lambda: 0.0
check("10. bar at 0 disables the hold (old signal-time behaviour)",
      not bg._hold_buy_popup("THIRD/USD", "BUY THIRD NOW", "x", None))
bg._scout_push_usd = _before_fn

# ── 3. the delivery ────────────────────────────────────────────────────
SENT.clear()
bg._fire_pending_buy(PAIR, w, stamp)
_kinds = [s[0] for s in SENT]
check("11. the push trigger delivers the phone push only (the pop-up already fired on the pick)",
      _kinds == ["push"], SENT)
check("12. the phone push rides the Scout Pro title",
      SENT[0][1] == "Scout Pro"
      and SENT[0][2].splitlines()[0] == "Buy TESTONLY Now",
      SENT[0])
check("13. the push says why it fired",
      "why:" in SENT[0][2] and "spread" in SENT[0][2],
      (SENT, stamp))
check("14. the held call is consumed once",
      PAIR not in bg._PENDING_BUY_POPUPS)
SENT.clear()
bg._fire_pending_buy(PAIR, w, stamp)
check("15. a crossing with nothing held logs only — no duplicate alert",
      SENT == [], SENT)

# ── 4. the ledger fields ───────────────────────────────────────────────
fields = bg._timing_fields(w, ENTRY)
check("16. the close carries signal, crossing and latency",
      fields.get("signal_ts") == SIGNAL
      and fields.get("profit_ts") == stamp["profit_ts"]
      and fields.get("min_to_profit") == stamp["profit_min"]
      and fields.get("profit_pnl_usd") == stamp["profit_pnl_usd"], fields)
check("17. a row that never crossed carries no crossing fields",
      "profit_ts" not in bg._timing_fields({"added": SIGNAL}, ENTRY))

# ── 5. a held call dies with its row, on every close path ──────────────


class _Cap(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.INFO)
        self.recs = []

    def emit(self, rec):
        self.recs.append(rec.getMessage())


cap = _Cap()
bg.logger.addHandler(cap)
_level = bg.logger.level
bg.logger.setLevel(logging.INFO)


def hold(pair="XPL/USD", age=0.0):
    bg._PENDING_BUY_POPUPS[pair] = {
        "title": f"BUY {pair.split('/')[0]} NOW", "message": "m",
        "spoken": None, "epoch": time.time() - age,
        "ts": "2026-11-25T09:00:00-07:00"}


bg._PENDING_BUY_POPUPS.clear()
cap.recs.clear()
hold(age=300)
check("18. the GET OUT close drops the held call and says so",
      bg._drop_held_buy("XPL/USD", "the GET OUT call closed the position",
                        force=True)
      and "XPL/USD" not in bg._PENDING_BUY_POPUPS
      and any("DROPPED CLOSED" in m and "GET OUT call closed" in m
              for m in cap.recs), cap.recs)

bg._PENDING_BUY_POPUPS.clear()
hold(age=0)
check("19. a just-held call survives the hold -> track grace",
      not bg._drop_held_buy("XPL/USD", "x")
      and "XPL/USD" in bg._PENDING_BUY_POPUPS)

bg._PENDING_BUY_POPUPS.clear()
cap.recs.clear()
hold(age=300)
bg._reconcile_held_buys({})
check("20. a row gone from the book drops the aged hold (SOLD / a wipe)",
      "XPL/USD" not in bg._PENDING_BUY_POPUPS
      and any("gone from the book" in m for m in cap.recs), cap.recs)

_wpath = bg.CONTEST_WATCH_JSON
bg.CONTEST_WATCH_JSON = str(pathlib.Path(tempfile.mkdtemp()) / "watch.json")
bg._PENDING_BUY_POPUPS.clear()
cap.recs.clear()
hold("KEEP/USD")
hold("TOMB/USD", age=400)
try:
    ok = bg._save_contest_watch({"TOMB/USD": None,
                                 "KEEP/USD": {"pair": "KEEP/USD", "entry": 1.0}})
    check("21. a tombstoning save drops only the closed pair's held call",
          bool(ok) and "TOMB/USD" not in bg._PENDING_BUY_POPUPS
          and "KEEP/USD" in bg._PENDING_BUY_POPUPS
          and any("TOMB/USD" in m and "tombstoned" in m for m in cap.recs),
          (ok, list(bg._PENDING_BUY_POPUPS), cap.recs))
finally:
    bg.CONTEST_WATCH_JSON = _wpath
    bg._PENDING_BUY_POPUPS.clear()
    bg.logger.setLevel(_level)
    bg.logger.removeHandler(cap)

# ── 6. the peak in dollars rides every closed row ──────────────────────

_row = {"added": "2026-11-25T09:00:00-07:00",
        "high": 1.05, "size": 100.0,
        "high_ts": "2026-11-25T09:12:30-07:00"}
_tf = bg._timing_fields(_row, 1.0, "XPL/USD")
_expect = round(bg._net_pnl_usd(1.0, 1.05, 100.0, "XPL/USD"), 2)
check("22. the close stamps the peak in real dollars and when it was hit",
      _tf.get("peak_net_usd") == _expect and _expect > 1.0
      and _tf.get("peak_src") == "watch"
      and _tf.get("peak_ts") == "2026-11-25T09:12:30-07:00"
      and _tf.get("min_to_peak") == 12.5, _tf)

_no_ts = bg._timing_fields({"added": SIGNAL, "high": 1.02, "size": 100.0},
                           1.0, "XPL/USD")
check("23. a row with no high_ts still stamps the peak dollars",
      _no_ts.get("peak_net_usd") is not None
      and "peak_ts" not in _no_ts and "min_to_peak" not in _no_ts, _no_ts)

_src = open("background_scanner.py", encoding="utf-8").read()
_app = open("app.py", encoding="utf-8").read()
check("24. both close writers stamp the peak (GET OUT and the manual SOLD)",
      "_timing_fields(w, _entry_x, pair)" in _src
      and "_bst._timing_fields(_sw, _entry, _sp)" in _app
      and 'w["high_ts"] = _now_mst().isoformat()' in _src)

check("25. every close path clears the hold (GET OUT, tombstone save, absence)",
      _src.count("_drop_held_buy(") >= 4
      and "_reconcile_held_buys(watch)" in _src
      and "A HELD BUY DIES WITH ITS ROW" in _src, _src.count("_drop_held_buy("))

print()
if FAILED:
    print(f"RESULT: {len(FAILED)} FAILED -> {FAILED}")
    raise SystemExit(1)
print(f"RESULT: {PASSED} passed, 0 failed")
