"""Focused tests for the Kraken Funded $100,000 10-slot paper book.

Paper only. Uses synthetic bars and a temporary directory; never writes the
live book, live state, contest ledger, scanner, bot, console or push path.
"""
from __future__ import annotations

import ast
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
SANDBOX = BASE.parent / "scout_sandbox"
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(SANDBOX))

import daily_health_check as dh  # noqa: E402
import watch_list_funded100k_forward as wf  # noqa: E402

PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail))
    PASS += 1 if ok else 0
    FAIL += 0 if ok else 1


TD = tempfile.TemporaryDirectory(prefix="funded100k_book_test_")
TP = Path(TD.name)
BOOK = TP / "book"
(BOOK / "logs").mkdir(parents=True)
wf.HERE = BOOK
wf.LOG_PATH = BOOK / "logs" / "watch_list_funded100k_forward.log"
wf.PID_PATH = BOOK / "funded100k_watch_list.pid"
wf.PASS_RULE_PATH = BOOK / "watch_list_funded100k_forward_pass_rule_2026_12_23.md"
wf.DB_PATH = BOOK / "test_ohlcv.db"

SPREADS = {c: 0.01 for c in wf.COINS}


def bar(ts, o, h, l, c):
    return {"ts": int(ts), "open": float(o), "high": float(h),
            "low": float(l), "close": float(c), "volume": 1000.0}


def fresh_state(t0=1_800_000_000):
    return wf.new_state(t0, {c: 100.0 for c in wf.COINS}, SPREADS)


def reset_events():
    p = wf.paths_for()["events"]
    if p.exists():
        p.unlink()


def read_events():
    p = wf.paths_for()["events"]
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def all_dicts(obj):
    out = []
    if isinstance(obj, dict):
        out.append(obj)
        for v in obj.values():
            out.extend(all_dicts(v))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(all_dicts(v))
    return out


# 1. Plan constants and book identity.
check("1.1 book key is named for the funded 10-slot plan",
      wf.BOOK_KEY == "watchpath_funded100k_10slot_13coin_w24_x2p5_g5_s1_h180",
      wf.BOOK_KEY)
check("1.2 13 funded coins, 10 slots of $10,000, $100,000 principal",
      len(wf.COINS) == 13 and wf.SLOT_COUNT == 10
      and wf.SLOT_USD == 10000.0 and wf.PRINCIPAL == 100000.0
      and set(wf.COINS) == {"XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD",
                            "AVAXUSD", "UNIUSD", "ADAUSD", "NEARUSD",
                            "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"},
      (len(wf.COINS), wf.SLOT_COUNT, wf.SLOT_USD))
check("1.3 entry/exit/funded numbers match the plan",
      wf.W_MIN == 24 and wf.MOVE_FRAC == 0.025 and wf.GOAL_FRAC == 0.05
      and wf.STOP_FRAC == 0.01 and wf.HOLD_MIN == 180
      and wf.PAYOUT_TARGET_USD == 124000.0 and wf.PAYCHECK_USD == 12000.0
      and wf.CUSHION_USD == 12000.0 and wf.LOSS_LINE_USD == 97000.0
      and wf.FEE_USD == 1000.0,
      (wf.W_MIN, wf.MOVE_FRAC, wf.GOAL_FRAC, wf.STOP_FRAC, wf.HOLD_MIN,
       wf.PAYOUT_TARGET_USD, wf.PAYCHECK_USD, wf.CUSHION_USD,
       wf.LOSS_LINE_USD, wf.FEE_USD))

# 2. Health check reads this writer source and expects the tally.
check("2.1 health check includes the new writer file",
      "watch_list_funded100k_forward.py" in dh.PAPER_BOOK_WRITER_FILES,
      dh.PAPER_BOOK_WRITER_FILES)
keys, errors = dh.paper_book_keys()
check("2.2 health check expects the new book tally from writer code",
      wf.BOOK_KEY in keys and not errors
      and f"paper_forward_{wf.BOOK_KEY}_tally.json"
      in dh.paper_book_expected(),
      [k for k in keys if "funded100k" in k])

# 3. New state: starts flat at the newest bar, ten free slots, no trades.
t0 = 1_800_000_000
st = fresh_state(t0)
check("3.1 first state starts flat at the newest bar",
      st["start_bar_ts"] == t0 and st["last_processed_1m_ts"] == t0
      and st["closed_trades"] == 0 and st["trades"] == []
      and st["forward_only"] is True and st["seeded_from_old_tape"] is False,
      (st["start_bar_ts"], st["closed_trades"], st["forward_only"]))
check("3.2 first state has ten free slots and $100,000 balance",
      len(st["slots"]) == 10
      and all(s["state"] == "free" for s in st["slots"])
      and st["account_balance"] == 100000.0
      and st["challenge_no"] == 1 and st["paychecks_taken"] == 0
      and st["fees_paid_usd"] == 0.0,
      (len(st["slots"]), st["account_balance"], st["challenge_no"]))
check("3.3 every first-state row is paper-only with sent:false",
      all(d.get("sent") is False and d.get("paper_only") is True
          and d.get("phone_push") is False
          and d.get("live_config_changed") is False
          for d in [st] + st["slots"]),
      [(d.get("sent"), d.get("paper_only")) for d in [st] + st["slots"]][:3])

# 4. Signal on a closed bar queues entry for the next bar open (no lookahead).
reset_events()
st = fresh_state(t0)
wf.step_bar(st, t0, {"ZECUSD": bar(t0, 100, 100.5, 99.9, 103.0)},
            {"ZECUSD": 100.0}, SPREADS)
check("4.1 +2.5% close over 24m arms a signal but does not enter on that bar",
      len(st["open_positions"]) == 0 and len(st["pending_entries"]) == 1
      and st["pending_entries"][0]["coin"] == "ZECUSD"
      and st["pending_entries"][0]["signal_bar_ts"] == t0
      and st["pending_entries"][0]["enter_after_ts"] == t0 + 60,
      (len(st["open_positions"]), st["pending_entries"]))
wf.step_bar(st, t0 + 60, {"ZECUSD": bar(t0 + 60, 103.1, 103.2, 103.0, 103.15)},
            {"ZECUSD": 100.0}, SPREADS)
slots_open = [s for s in st["slots"] if s["state"] == "open"]
check("4.2 entry fills at the next bar open with entry, goal and stop",
      len(slots_open) == 1
      and slots_open[0]["entry_ts"] == t0 + 60
      and abs(slots_open[0]["entry_px"] - 103.1) < 1e-9
      and abs(slots_open[0]["goal_px"] - 103.1 * 1.05) < 1e-6
      and abs(slots_open[0]["stop_px"] - 103.1 * 0.99) < 1e-6
      and slots_open[0]["notional_usd"] == 10000.0
      and slots_open[0]["hold_min"] == 180,
      slots_open[0] if slots_open else None)
ev = read_events()
check("4.3 slot entry event records state, entry, goal, stop and sent:false",
      any(e["event"] == "slot_entry" and e.get("slot_state") == "open"
          and e.get("entry_px") == 103.1 and e.get("goal_px")
          and e.get("stop_px") and e.get("sent") is False
          and e.get("phone_push") is False for e in ev),
      [e.get("event") for e in ev])

# 5. Ten-slot cap and one open trade per coin across all 13 coins.
reset_events()
st = fresh_state(t0)
bars_sig = {c: bar(t0, 100, 100.5, 99.9, 103.0) for c in wf.COINS}
wf.step_bar(st, t0, bars_sig, {c: 100.0 for c in wf.COINS}, SPREADS)
check("5.1 all 13 coins queue a signal on the same bar",
      len(st["pending_entries"]) == 13,
      len(st["pending_entries"]))
bars_open = {c: bar(t0 + 60, 103.1, 103.2, 103.0, 103.15) for c in wf.COINS}
wf.step_bar(st, t0 + 60, bars_open, {c: 100.0 for c in wf.COINS}, SPREADS)
open_slots = [s for s in st["slots"] if s["state"] == "open"]
coins_open = [s["coin"] for s in open_slots]
check("5.2 only 10 slots fill; no coin gets two open slots",
      len(open_slots) == 10 and len(set(coins_open)) == 10
      and len({s["slot_id"] for s in open_slots}) == 10
      and st["counters"]["signals_skipped_no_slot"] == 3,
      (len(open_slots), st["counters"]["signals_skipped_no_slot"], coins_open))
check("5.3 unfilled signals are logged as skipped with sent:false",
      sum(1 for e in read_events()
          if e["event"] == "signal_skipped_no_slot"
          and e.get("sent") is False) == 3,
      [e["event"] for e in read_events() if "skipped" in e.get("event", "")])

# 6. Goal, stop-first tie, and 180-minute hold exits.
for label, bar_next, want_reason, want_outcome in (
    ("goal", bar(t0 + 60, 100.0, 105.2, 99.9, 105.0), "goal", "goal"),
    ("stop_first", bar(t0 + 60, 100.0, 105.2, 98.9, 103.0), "stop", "stop"),
):
    st = fresh_state(t0)
    wf.open_position(st, st["slots"][0], bar(t0, 100, 100.5, 99.9, 103.0),
                     100.0, {"coin": "ZECUSD", "signal_bar_ts": t0 - 60,
                             "signal_close": 100.0, "close_24m_ago": 97.5,
                             "move_pct": 2.56}, "signal", SPREADS)
    wf.step_bar(st, t0 + 60, {"ZECUSD": bar_next}, {"ZECUSD": 97.5}, SPREADS)
    tr = st["trades"][-1] if st["trades"] else {}
    slot = st["slots"][0]
    check(f"6.{1 if label == 'goal' else 2} exit {label} records exit and re-arm wait",
          tr.get("reason") == want_reason and tr.get("outcome") == want_outcome
          and slot["state"] == "rearm_pending"
          and slot["exit_ts"] == t0 + 60
          and slot["rearm_after_ts"] == t0 + 120
          and slot["goal_px"] and slot["stop_px"]
          and tr.get("sent") is False,
          (tr.get("reason"), tr.get("outcome"), slot["state"],
           slot.get("rearm_after_ts")))
st = fresh_state(t0)
wf.open_position(st, st["slots"][0], bar(t0, 100, 100.5, 99.9, 100.2),
                 100.0, {"coin": "ZECUSD", "signal_bar_ts": t0 - 60,
                         "signal_close": 100.0, "close_24m_ago": 97.5,
                         "move_pct": 2.56}, "signal", SPREADS)
wf.step_bar(st, t0 + 180 * 60, {"ZECUSD": bar(t0 + 180 * 60, 100.0, 100.3, 99.8, 100.1)},
            {"ZECUSD": 100.0}, SPREADS)
tr = st["trades"][-1] if st["trades"] else {}
check("6.3 hold 180 minutes exits at the bar close",
      tr.get("reason") == "time" and tr.get("outcome") == "time"
      and tr.get("exit_px") == 100.1,
      (tr.get("reason"), tr.get("exit_px")))

# 7. Slot re-arms at next bar open only while the signal is still on.
reset_events()
st = fresh_state(t0)
wf.step_bar(st, t0, {"ZECUSD": bar(t0, 100, 100.5, 99.9, 103.0)},
            {"ZECUSD": 100.0}, SPREADS)
wf.step_bar(st, t0 + 60, {"ZECUSD": bar(t0 + 60, 103.1, 109.0, 103.0, 104.0)},
            {"ZECUSD": 100.0}, SPREADS)
# 104.0 is +4% over the 100.0 24m-ago close: signal still on; exit hit goal.
check("7.1 goal exit leaves the slot waiting for the next bar open",
      st["slots"][0]["state"] == "rearm_pending"
      and st["slots"][0]["rearm_after_ts"] == t0 + 120
      and st["slots"][0]["exit_reason"] == "goal",
      (st["slots"][0]["state"], st["slots"][0].get("exit_reason")))
wf.step_bar(st, t0 + 120, {"ZECUSD": bar(t0 + 120, 104.5, 104.6, 104.4, 104.55)},
            {"ZECUSD": 100.0}, SPREADS)
slot = st["slots"][0]
ev = read_events()
check("7.2 slot re-arms at next bar open when the signal is still on",
      slot["state"] == "open" and slot["entry_source"] == "rearm"
      and abs(slot["entry_px"] - 104.5) < 1e-9
      and slot["rearm_ts"] == t0 + 120
      and slot["rearm_status"] == "armed"
      and any(e["event"] == "slot_rearm" and e.get("armed") is True
              and e.get("sent") is False for e in ev),
      (slot["state"], slot.get("entry_source"), slot.get("entry_px"),
       slot.get("rearm_ts")))
reset_events()
st = fresh_state(t0)
wf.step_bar(st, t0, {"ZECUSD": bar(t0, 100, 100.5, 99.9, 103.0)},
            {"ZECUSD": 100.0}, SPREADS)
wf.step_bar(st, t0 + 60, {"ZECUSD": bar(t0 + 60, 103.1, 109.0, 103.0, 100.5)},
            {"ZECUSD": 100.0}, SPREADS)
wf.step_bar(st, t0 + 120, {"ZECUSD": bar(t0 + 120, 100.6, 100.7, 100.5, 100.6)},
            {"ZECUSD": 100.0}, SPREADS)
slot = st["slots"][0]
ev = read_events()
check("7.3 slot becomes free when the signal is off at the next bar open",
      slot["state"] == "free" and len(st["open_positions"]) == 0
      and slot["rearm_status"] == "signal_off"
      and any(e["event"] == "slot_rearm" and e.get("armed") is False
              and e.get("reason") == "signal off" for e in ev),
      (slot["state"], slot.get("rearm_status")))

# 8. Funded rule: contest pass, paycheck, cushion move, fee only on loss.
reset_events()
st = fresh_state(t0)
wf.take_paycheck(st, t0, 124000.0)
ev = read_events()
check("8.1 payout target takes $12,000 paycheck and keeps $12,000 cushion",
      st["account_balance"] == 112000.0
      and st["paychecks_taken"] == 1 and st["contests_passed"] == 1
      and st["withdrawn_usd"] == 12000.0
      and st["cushion_kept_usd"] == 12000.0
      and st["cushion_usd"] == 12000.0
      and st["fees_paid_usd"] == 0.0 and st["fee_count"] == 0,
      (st["account_balance"], st["paychecks_taken"], st["cushion_usd"],
       st["fees_paid_usd"]))
check("8.2 contest pass, paycheck and cushion move are recorded",
      [e["event"] for e in ev] == ["contest_pass", "paycheck", "cushion_move"]
      and ev[1]["amount_usd"] == 12000.0
      and ev[2]["target_usd"] == 12000.0
      and all(e.get("sent") is False and e.get("paper_only") is True
              for e in ev),
      [(e["event"], e.get("amount_usd"), e.get("sent")) for e in ev])
# A normal winning/resolving trade below target must not charge a fee.
reset_events()
st = fresh_state(t0)
wf.open_position(st, st["slots"][0], bar(t0, 100, 100.5, 99.9, 100.2),
                 100.0, {"coin": "ZECUSD", "signal_bar_ts": t0 - 60,
                         "signal_close": 100.0, "close_24m_ago": 97.5,
                         "move_pct": 2.56}, "signal", SPREADS)
wf.step_bar(st, t0 + 60, {"ZECUSD": bar(t0 + 60, 100.0, 100.5, 98.9, 99.5)},
            {"ZECUSD": 100.0}, SPREADS)
check("8.3 a small stop loss does not charge the $1,000 fee",
      st["fees_paid_usd"] == 0.0 and st["fee_count"] == 0
      and st["challenge_no"] == 1 and st["closed_trades"] == 1,
      (st["fees_paid_usd"], st["fee_count"], st["challenge_no"]))
# Loss line breach: fee $1,000, restart at $100,000, fresh 10 free slots.
reset_events()
st = fresh_state(t0)
st["account_balance"] = 97050.0
st["balance"] = 97050.0
wf.open_position(st, st["slots"][0], bar(t0, 100, 100.5, 99.9, 100.2),
                 100.0, {"coin": "ZECUSD", "signal_bar_ts": t0 - 60,
                         "signal_close": 100.0, "close_24m_ago": 97.5,
                         "move_pct": 2.56}, "signal", SPREADS)
wf.step_bar(st, t0 + 60, {"ZECUSD": bar(t0 + 60, 100.0, 100.5, 98.0, 98.5)},
            {"ZECUSD": 100.0}, SPREADS)
ev = read_events()
fee_ev = [e for e in ev if e["event"] == "fee"]
check("8.4 loss line breach charges $1,000 fee and restarts at $100,000",
      st["fees_paid_usd"] == 1000.0 and st["fee_count"] == 1
      and st["contests_lost"] == 1 and st["challenge_no"] == 2
      and st["account_balance"] == 100000.0
      and all(s["state"] == "free" for s in st["slots"])
      and len(st["open_positions"]) == 0
      and len(fee_ev) == 1 and fee_ev[0]["amount_usd"] == 1000.0
      and fee_ev[0]["sent"] is False,
      (st["fees_paid_usd"], st["challenge_no"], st["account_balance"],
       [e["event"] for e in ev]))

# 9. Every row records sent:false and the module cannot reach a push path.
reset_events()
st = fresh_state(t0)
wf.open_position(st, st["slots"][0], bar(t0, 100, 100.5, 99.9, 103.0),
                 100.0, {"coin": "ZECUSD", "signal_bar_ts": t0 - 60,
                         "signal_close": 100.0, "close_24m_ago": 97.5,
                         "move_pct": 2.56}, "signal", SPREADS)
wf.step_bar(st, t0 + 60, {"ZECUSD": bar(t0 + 60, 103.1, 109.0, 103.0, 104.0)},
            {"ZECUSD": 100.0}, SPREADS)
wf.log_event({"event": "hostile_sent_check", "sent": True,
              "phone_push": True, "paper_only": False})
ev = read_events()
tally = wf.build_tally(st)
state_rows = [d for d in all_dicts(st) if "sent" in d]
tally_rows = [d for d in all_dicts(tally) if "sent" in d]
check("9.1 log_event forces sent:false even if a row asks for sent:true",
      ev and all(e.get("sent") is False and e.get("phone_push") is False
                 and e.get("paper_only") is True for e in ev),
      [e for e in ev if e["event"] == "hostile_sent_check"])
check("9.2 every state and tally row has sent:false",
      state_rows and tally_rows
      and all(d.get("sent") is False for d in state_rows + tally_rows)
      and all(d.get("sent") is False for d in tally["slots"])
      and all(d.get("sent") is False for d in tally["trades"]),
      (len(state_rows), len(tally_rows)))
src = Path(wf.__file__).read_text(encoding="utf-8")
forbidden = ("_send_ntfy", "_push_to_phone", "send_alert", "background_scanner",
             "import requests", "import urllib", "urllib.request", "smtplib",
             "import ntfy", "ntfy.sh", "socket", "http.client",
             "telegram", "pushbullet", "webhook")
hits = [x for x in forbidden if x in src]
check("9.3 source has no push, network or scanner path",
      not hits, hits)
tree = ast.parse(src)
imports = set()
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        imports.update(a.name.split(".")[0] for a in node.names)
    elif isinstance(node, ast.ImportFrom) and node.module:
        imports.add(node.module.split(".")[0])
check("9.4 imports are stdlib + spread_table only",
      imports <= {"__future__", "argparse", "json", "os", "sqlite3",
                  "subprocess", "sys", "time", "datetime", "pathlib",
                  "spread_table"},
      sorted(imports))

# 10. Forward-only cycle starts at the newest bar and processes only new bars.
now0 = 1_800_100_000
cutoff = ((now0 - 60) // 60) * 60
db = wf.DB_PATH
con = sqlite3.connect(str(db))
con.execute("create table if not exists ohlcv1m (pair text, ts integer, "
            "open real, high real, low real, close real, volume real)")
# Old tape bars with a huge move (must not seed trades).
for c in wf.COINS:
    for k in range(1, 5):
        ts_old = cutoff - 3 * 86400 - k * 60
        con.execute("insert into ohlcv1m values (?,?,?,?,?,?,?)",
                    (c, ts_old, 100, 200, 99, 190, 1000))
# Reference close 24m before the first new signal bar.
con.execute("insert into ohlcv1m values (?,?,?,?,?,?,?)",
            ("ZECUSD", cutoff - 1380, 100, 100.2, 99.8, 100.0, 1000))
# Newest bar at start.
for c in wf.COINS:
    con.execute("insert into ohlcv1m values (?,?,?,?,?,?,?)",
                (c, cutoff, 100, 100.2, 99.8, 100.0, 1000))
con.commit()
con.close()
reset_events()
tally1 = wf.cycle(now_ts=now0)
st1 = wf.load_state()
check("10.1 first cycle starts at the newest closed bar, not old tape",
      tally1 is not None and st1["start_bar_ts"] == cutoff
      and st1["last_processed_1m_ts"] == cutoff
      and st1["closed_trades"] == 0 and st1["trades"] == []
      and len(st1["open_positions"]) == 0
      and all(s["state"] == "free" for s in st1["slots"]),
      (st1["start_bar_ts"], cutoff, st1["closed_trades"]))
# Add next two real bars: signal at cutoff+60, entry at cutoff+120 open.
con = sqlite3.connect(str(db))
con.execute("insert into ohlcv1m values (?,?,?,?,?,?,?)",
            ("ZECUSD", cutoff + 60, 100.0, 103.1, 99.9, 103.0, 1000))
con.execute("insert into ohlcv1m values (?,?,?,?,?,?,?)",
            ("ZECUSD", cutoff + 120, 103.2, 103.4, 103.1, 103.3, 1000))
con.commit()
con.close()
tally2 = wf.cycle(now_ts=cutoff + 180)
st2 = wf.load_state()
op = st2["open_positions"]
check("10.2 forward cycle enters at the next bar open only after the start bar",
      len(op) == 1 and op[0]["coin"] == "ZECUSD"
      and op[0]["entry_ts"] == cutoff + 120
      and abs(op[0]["entry_px"] - 103.2) < 1e-9,
      [(o.get("coin"), o.get("entry_ts"), o.get("entry_px")) for o in op])
check("10.3 live tally carries sent:false and the start bar",
      tally2 and tally2.get("sent") is False
      and tally2.get("start_bar_ts") == cutoff
      and tally2.get("slot_count") == 10
      and len(tally2.get("slots") or []) == 10
      and all(s.get("sent") is False for s in tally2.get("slots") or []),
      (tally2.get("sent"), tally2.get("start_bar_ts")))

print(f"\n{PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
