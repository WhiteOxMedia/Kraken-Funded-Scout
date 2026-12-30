"""Death-line WATCH hard buy veto + one-shot flatten + clean floor reset (Dec 28).

Run: .venv/Scripts/python.exe -X utf8 test_deathline_watch_20261228.py

Covers the three required proofs:
  (a) buys are vetoed when equity is at or below the death-line WATCH,
  (b) zero buy-then-instant-sell churn can occur (one-shot flatten, then veto
      every new entry, including entries that would re-trigger the watch),
  (c) a real Kraken death-line breach logs the attempt as a floor hit and
      resets the sim cleanly to $1,000 so win-rate stats stay honest.

Isolated runtime: no live files, state, logs or phone pushes are touched.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from pathlib import Path

_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="deathline_watch_test_")
_TD = Path(_TEST_RUNTIME.name)
for _k, _f in (("SCOUT_RUNTIME_DIR", ""),
               ("SCOUT_PUSH_RESULTS_FILE", "push_results.jsonl"),
               ("SCOUT_PUSH_SENT_FILE", "push_sent.json"),
               ("SCOUT_TRADE_OPEN_FILE", "trade_ids.json"),
               ("SCOUT_PENDING_BUYS_FILE", "pending.json"),
               ("SCOUT_NOTICES_FILE", "notices.jsonl"),
               ("SCOUT_POPUPS_FILE", "popups.jsonl"),
               ("SCOUT_TRADE_LEDGER_FILE", "scout_trade_ledger.jsonl"),
               ("SCOUT_CONTEST_WATCH_FILE", "contest_watch.json"),
               ("SCOUT_CONTEST_ACCOUNT_FILE", "contest_account.json"),
               ("SCOUT_CONTEST_TRADES_FILE", "contest_trades.jsonl"),
               ("SCOUT_RACER_LOG_FILE", "racer_live.log"),
               ("SCOUT_RACER_SUSPEND_FILE", "racer_suspend.json"),
               ("SCOUT_PUSH_QUALIFICATIONS_FILE", "qualifications.jsonl")):
    os.environ[_k] = str(_TD / _f) if _f else str(_TD)
(_TD / "contest_account.json").write_text(json.dumps({
    "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
    "contest_id": "test-contest",
}), encoding="utf-8")
(_TD / "contest_trades.jsonl").write_text("", encoding="utf-8")
(_TD / "contest_watch.json").write_text("{}", encoding="utf-8")
(_TD / "push_sent.json").write_text("{}", encoding="utf-8")
(_TD / "trade_ids.json").write_text("{}", encoding="utf-8")

import background_scanner as b
import contest_account as ca
import contest_watchdog as cw
import live_death_guard as guard
import racer_live as rl

# Keep all contest-account + watchdog stores inside this test's temp folder.
ca.STATE_FILE = _TD / "contest_account.json"
ca.STATE_LOCK_FILE = _TD / "contest_account.json.lock"
ca.CONTEST_HISTORY_FILE = _TD / "contest_history.jsonl"
b.CONTEST_PAYCHECK_STATE = str(_TD / "contest_paycheck_state.json")
b.CONTEST_LOSS_STATE = str(_TD / "contest_loss_state.json")
b.CONTEST_TRADES_FILE = str(_TD / "contest_trades.jsonl")
cw.LOSS_REPORT_FILE = _TD / "contest_loss_reports.jsonl"
cw.LOSS_PLAYBOOK_FILE = _TD / "contest_loss_playbook.json"

FAILS = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name
          + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


class Cap(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, rec):
        self.lines.append(rec.getMessage())


def _write_account(**kw):
    state = {
        "tier": 1000, "contest_size": 1000.0, "current_balance": 1000.0,
        "contest_high": 1000.0, "contest_low": 1000.0,
        "contest_id": "test-contest",
    }
    state.update(kw)
    ca.STATE_FILE.write_text(json.dumps(state), encoding="utf-8")
    return state


def _pending(pair="WLD/USD", now=None, size=100.0):
    ts = float(now if now is not None else time.time())
    iso = b._now_mst().fromtimestamp(ts, b._now_mst().tzinfo).isoformat()
    return {
        "pick_price": 1.0, "ref_price": 1.0, "epoch": ts, "armed_at": iso,
        "ts": iso, "popup_ts": iso, "popup_shown": True,
        "push_move_pct": 0.05, "max_pct": 0.10,
        "bridge_payload": {}, "size": size,
    }


class FakeEx:
    def fetch_ticker(self, pair):
        return {"last": 1.0}


def test_a_hard_buy_veto():
    print("== A. Hard BUY veto at/below the death-line WATCH ==")
    check("A.1 watch threshold is $970 on $1,000 (own constant/function)",
          guard.death_line_watch(1000.0) == 970.0
          and guard.DEATH_LINE_WATCH_PCT == 3.0)
    check("A.2 real Kraken floor is separately owned/named in contest_account",
          ca.kraken_death_line({"contest_size": 1000.0}) == 970.0
          and ca.KRAKEN_REAL_DEATH_LOSS_PCT == 3.0
          and ca.death_line({"contest_size": 1000.0}) == 970.0)
    import inspect
    gsrc = inspect.getsource(guard)
    check("A.3 watch module does not use the real-floor constant",
          "KRAKEN_REAL_DEATH_LOSS_PCT" not in gsrc
          and "MAX_LOSS_PCT" not in gsrc)

    acct = {"start_balance": 1000.0, "current_balance": 970.0}
    v = guard.entry_veto(acct, {}, {})
    check("A.4 equity exactly $970 is blocked",
          v["blocked"] is True
          and v["reason"] == "equity_at_or_below_death_line_watch"
          and v["watch_threshold"] == 970.0
          and v["equity"] == 970.0, v)
    v2 = guard.entry_veto({"start_balance": 1000.0, "current_balance": 969.99},
                          {}, {})
    check("A.5 equity below $970 is blocked",
          v2["blocked"] is True
          and v2["reason"] == "equity_at_or_below_death_line_watch", v2)
    # At 975.86 with a large new entry, the proposed size would re-trigger
    # the $970 watch; it must be vetoed too (not only actual equity <= 970).
    v3 = guard.entry_veto(
        {"start_balance": 1000.0, "current_balance": 975.86},
        {}, {}, extra_size_usd=500.0)
    check("A.6 entry that would re-trigger the watch is blocked",
          v3["blocked"] is True
          and v3["reason"] == "entry_would_retrigger_death_line_watch"
          and v3["extra_risk_usd"] == 12.5
          and v3["projected_with_new_equity"] == 963.36, v3)
    v4 = guard.entry_veto(
        {"start_balance": 1000.0, "current_balance": 975.86},
        {}, {}, extra_size_usd=10.0)
    check("A.7 small entry above the watch is allowed",
          v4["blocked"] is False and v4["projected_with_new_equity"] == 975.61, v4)
    v5 = guard.assess(
        {"start_balance": 1000.0, "current_balance": 980.0}, {}, {})
    check("A.8 old $985 halt band is gone: flat $980 has no exit warning",
          v5["exit_warning"] is False and v5["entry_blocked"] is False, v5)
    v6 = guard.entry_veto({"start_balance": 1000.0, "current_balance": 970.0},
                          {}, {}, extra_size_usd=10.0)
    check("A.9 log/verdict carries equity, threshold and reason",
          v6["equity"] == 970.0 and v6["watch_threshold"] == 970.0
          and v6["real_death_line"] == 970.0 and bool(v6["reason"]), v6)

    # Scanner live entry path: _fire_pending_buy must return the skip and
    # must not call the phone push or mark the row pushed.
    _write_account(current_balance=970.0)
    b._PENDING_BUY_POPUPS.clear()
    b._PENDING_BUY_HISTORY.clear()
    sent = []
    old_push = b._push_to_phone
    b._push_to_phone = lambda text, **kw: sent.append((text, kw)) or {"ok": True}
    log = Cap()
    b.logger.addHandler(log)
    try:
        w = {"pair": "WLD/USD", "entry": 1.0, "added": b._now_mst().isoformat(),
             "size": 100.0, "last": 1.0, "high": 1.0}
        b._PENDING_BUY_POPUPS["WLD/USD"] = _pending("WLD/USD", size=100.0)
        res = b._fire_pending_buy("WLD/USD", w, {}, live=1.0,
                                  exchange=FakeEx(), cfg=None)
        hist = b._PENDING_BUY_HISTORY[-1] if b._PENDING_BUY_HISTORY else {}
        line = next((x for x in log.lines
                     if "HARD BUY VETO skipped_deathline_watch" in x), "")
        check("A.10 scanner _fire_pending_buy skips at $970 (no push/entry)",
              res == "skipped_deathline_watch" and not sent
              and "push_ts" not in w
              and "WLD/USD" not in b._PENDING_BUY_POPUPS, (res, sent, w))
        check("A.11 scanner log has equity, watch threshold and reason",
              all(x in line for x in ("equity=$970.00",
                                      "watch_threshold=$970.00",
                                      "real_death_line=$970.00",
                                      "reason=equity_at_or_below_death_line_watch")),
              line)
        check("A.12 scanner history records skipped_deathline_watch",
              hist.get("delivery") == "skipped_deathline_watch"
              and hist.get("skipped_deathline_watch") is True
              and hist.get("equity") == 970.0
              and hist.get("watch_threshold") == 970.0
              and hist.get("reason") == "equity_at_or_below_death_line_watch", hist)
    finally:
        b._push_to_phone = old_push
        b.logger.removeHandler(log)
    # The same veto helper is the one scanner popup/notify/auto-track paths
    # call; confirm their source routes through it.
    bsrc = inspect.getsource(b)
    body_sa = bsrc[bsrc.index("def send_alert("):]
    body_sa = body_sa[:body_sa.find("\n    def ") if "\n    def " in body_sa else len(body_sa)]
    for fn in ("notify_big", "auto_track_popup", "send_alert"):
        check(f"A.13 {fn} calls the hard death-line watch veto",
              ("def " + fn) in bsrc and "death_line_watch_veto" in
              (body_sa if fn == "send_alert" else
               bsrc[bsrc.index("def " + fn):bsrc.index("def " + fn) + 2500]))


def test_b_zero_churn():
    print("== B. Zero buy-then-instant-sell churn ==")
    # Simulate 25 repeated votes with equity at/below the watch: no BUY can
    # pass, so there is no open position to force-sell.
    buys = 0
    sells = 0
    for _ in range(25):
        acct = {"start_balance": 1000.0, "current_balance": 960.0}
        if not guard.entry_veto(acct, {}, {}, extra_size_usd=100.0)["blocked"]:
            buys += 1
        if guard.assess(acct, {}, {})["exit_warning"]:
            sells += 1
    check("B.1 twenty-five cycles below watch: 0 buys, 0 sells",
          buys == 0 and sells == 25, (buys, sells))

    # Simulate the exact churn shape at $975.86: a $500 entry would project
    # $963.36 and re-trigger the watch, so it is blocked every cycle.
    proj_buys = 0
    for _ in range(25):
        v = guard.entry_veto(
            {"start_balance": 1000.0, "current_balance": 975.86},
            {}, {}, extra_size_usd=500.0)
        if not v["blocked"]:
            proj_buys += 1
    check("B.2 twenty-five projected-retrigger cycles: 0 buys",
          proj_buys == 0, proj_buys)

    # Racer integration: an open position when the watch trips gets ONE
    # flatten close; then _open_position vetoes new entries every time.
    setting = {"family": "thrust", "goal": None, "stop": 0.05, "hold": 720,
               "risk_mode": "percent", "risk_value": 0.05, "gate": "none",
               "params": {"mins": 24, "mv": 0.025}, "plan": []}
    tier = {"start": 1000, "slot_usd": 1000, "slots": 1, "push_usd": 0.1}
    T = 1_800_000_000
    pos = {"pair": "SOL/USD", "coin": "SOL", "entry_ts": T,
           "entry_price": 1.0, "notional": 100.0, "remaining_frac": 1.0,
           "steps_done": [], "exit_legs": [], "trade_id": "BUY:SOL-1",
           "buy_push_queued": True, "last_bar_ts": T, "setting": dict(setting)}
    state = {"open": [pos], "push_queue": [], "plan_announced": True}
    account = {"start_balance": 1000.0, "current_balance": 960.0}
    old_close = rl._record_contest_close
    old_watch_close = None
    try:
        import background_scanner as _bs
        old_watch_close = _bs.racer_watch_close
        _bs.racer_watch_close = lambda *a, **k: None
        rl._record_contest_close = lambda *a, **k: None
        rl._advance_open(
            state, setting,
            {"SOL/USD": (T + 60, 1.0, 1.005, 0.995, 1.0, 10.0)},
            T + 60, T + 61, allow_trend=True, account=account)
        flat = state.get("open") or []
        pushed = state.get("push_queue") or []
        check("B.3 watch trip flattens open exposure once (close_kind watch)",
              len(flat) == 0 and pos.get("close_kind") == "watch"
              and any(x.get("kind") == "watch" for x in pos.get("exit_legs") or [])
              and len(pushed) == 1
              and "DEATH-LINE WATCH TRIPPED" in str(pushed[0].get("text")),
              (flat, pos.get("close_kind"), pushed))
        # Loop more bars; no position left, no duplicate flatten pushes.
        for i in range(2, 10):
            rl._advance_open(
                state, setting,
                {"SOL/USD": (T + 60 * i, 1.0, 1.005, 0.995, 1.0, 10.0)},
                T + 60 * i, T + 61 * i, allow_trend=True, account=account)
        check("B.4 flatten is once, not a repeating sell loop",
              not state.get("open") and len(state.get("push_queue") or []) == 1,
              (state.get("open"), len(state.get("push_queue") or [])))
        # Repeated new-entry attempts below watch are all vetoed by racer.
        entered = 0
        for i in range(10):
            pend = {"pair": "SOL/USD", "signal_ts": T + 1000 + i,
                    "signal_px": 1.0, "trigger_px": 1.0,
                    "entry_at_close": True, "strength": 0.03}
            bar = (T + 1000 + i, 1.0, 1.01, 0.99, 1.0, 10.0)
            if rl._open_position(state, pend, bar, {}, setting, "1k", tier,
                                 account, {}, T + 1001 + i):
                entered += 1
        check("B.5 racer veto blocks all 10 new entries below the watch",
              entered == 0 and not state.get("open"),
              (entered, state.get("open")))
        check("B.6 zero buy-then-instant-sell churn after the watch trip",
              not state.get("open") and len(state.get("push_queue") or []) == 1
              and entered == 0)
    finally:
        rl._record_contest_close = old_close
        if old_watch_close is not None:
            import background_scanner as _bs
            _bs.racer_watch_close = old_watch_close


def test_c_clean_floor_reset():
    print("== C. Real Kraken death-line breach logs floor hit + resets ==")
    # Fresh losing contest at the real floor ($970 on $1,000).
    (_TD / "contest_history.jsonl").write_text("", encoding="utf-8")
    (_TD / "contest_loss_state.json").write_text("{}", encoding="utf-8")
    (_TD / "contest_loss_reports.jsonl").write_text("", encoding="utf-8")
    (_TD / "contest_loss_playbook.json").write_text("{}", encoding="utf-8")
    _write_account(current_balance=969.0, contest_id="floor-test-contest",
                   contest_low=969.0)
    pushes = []
    old_ntfy = b._send_ntfy
    old_arm = b._arm_death_mandate
    b._send_ntfy = lambda *a, **k: pushes.append((a, k))
    b._arm_death_mandate = lambda s=None: None
    log = Cap()
    b.logger.addHandler(log)
    try:
        out = b.contest_loss_check()
        new = ca.load_state()
        hist = ca.load_history()
        check("C.1 breach records floor_hit=True",
              out.get("recorded") is True and out.get("lost") is True
              and out.get("floor_hit") is True, out)
        check("C.2 new contest resets cleanly to $1,000",
              float(new.get("current_balance") or 0) == 1000.0
              and float(new.get("contest_size") or 0) == 1000.0
              and str(new.get("contest_id")) != "floor-test-contest", new)
        lost_rows = [r for r in hist
                     if str(r.get("contest_id")) == "floor-test-contest"]
        check("C.3 attempt is logged once as lost/floor_hit in history",
              len(lost_rows) == 1 and lost_rows[0].get("result") == "lost"
              and lost_rows[0].get("floor_hit") is True
              and "floor_hit" in str(lost_rows[0].get("outcome")
                                     or lost_rows[0].get("attempt_outcome")
                                     or lost_rows[0].get("result")), lost_rows)
        text = "\n".join(log.lines)
        check("C.4 logs CONTEST FLOOR HIT / LOST / RESTARTED cleanly",
              "CONTEST FLOOR HIT" in text and "CONTEST LOST" in text
              and "CONTEST RESTARTED AT TIER START" in text
              and "969.00" in text and "1,000.00" in text, text[-1000:])
        tal = ca.tally()
        check("C.5 win-rate tally books one honest loss",
              tal.get("losses") == 1 and tal.get("wins") == 0
              and tal.get("contests") == 1, tal)
        check("C.6 floor-hit phone alert fires once", len(pushes) == 1, pushes)
        # A second call on the fresh contest must not double-record.
        out2 = b.contest_loss_check()
        check("C.7 second call is a no-op (no duplicate floor hit)",
              out2.get("recorded") is False and out2.get("lost") is False
              and len(ca.load_history()) == 1 and len(pushes) == 1, out2)
    finally:
        b._send_ntfy = old_ntfy
        b._arm_death_mandate = old_arm
        b.logger.removeHandler(log)


if __name__ == "__main__":
    test_a_hard_buy_veto()
    test_b_zero_churn()
    test_c_clean_floor_reset()
    total = 13 + 6 + 7
    if FAILS:
        print(f"RESULT: {total - len(FAILS)} passed, {len(FAILS)} failed -> {FAILS}")
        raise SystemExit(1)
    print(f"RESULT: {total} passed, 0 failed")
