"""Tests for the three re-implemented ideas (Dec 31, 2026).

Covers:
  1. Kraken stop-market sell helper + cancel/replace + exchange-stop tracking;
  2. entry drift guard helper and racer _open_position skip;
  3. small-profit exit floor helper, racer block, and stops never blocked.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

_TD = Path(tempfile.mkdtemp(prefix="cryptooracle_ideas_"))
os.environ["SCOUT_RUNTIME_DIR"] = str(_TD)
os.environ["SCOUT_RACER_LOG_FILE"] = str(_TD / "racer_live.log")
os.environ["SCOUT_CONTEST_WATCH_FILE"] = str(_TD / "contest_watch.json")
os.environ["SCOUT_TRADE_OPEN_FILE"] = str(_TD / "trade_ids.json")
os.environ["SCOUT_PUSH_SENT_FILE"] = str(_TD / "push_sent.json")
os.environ["SCOUT_POPUPS_FILE"] = str(_TD / "popups.jsonl")
os.environ["SCOUT_PUSH_RESULTS_FILE"] = str(_TD / "push_results.jsonl")
os.environ["SCOUT_NOTICES_FILE"] = str(_TD / "scout_notices.jsonl")
os.environ["SCOUT_LIVE_TRADES_FILE"] = str(_TD / "live_trades.jsonl")
os.environ["SCOUT_TRADE_LEDGER_FILE"] = str(_TD / "scout_trade_ledger.jsonl")
os.environ["SCOUT_PUSH_QUALIFICATIONS_FILE"] = str(_TD / "scout_push_qualifications.jsonl")
os.environ["SCOUT_PENDING_BUYS_FILE"] = str(_TD / "scout_pending_buys.json")
os.environ["SCOUT_CONTEST_ACCOUNT_FILE"] = str(_TD / "contest_account.json")
os.environ["SCOUT_CONTEST_TRADES_FILE"] = str(_TD / "contest_trades.jsonl")
os.environ["SCOUT_RULES6_STATE"] = str(_TD / "contest_rules6_state.json")
os.environ["SCOUT_RULES6_JOURNAL"] = str(_TD / "contest_rules6_journal.jsonl")
os.environ["SCOUT_EXCHANGE_STOPS_FILE"] = str(_TD / "exchange_stop_orders.json")
os.environ["SCOUT_EXCHANGE_STOP_EVENTS"] = str(_TD / "exchange_stop_events.jsonl")
(_TD / "contest_account.json").write_text(json.dumps({
    "tier": 1000, "contest_size": 1000, "current_balance": 1000,
    "contest_id": "test-contest",
}), encoding="utf-8")
(_TD / "contest_trades.jsonl").write_text("", encoding="utf-8")

import entry_exit_guards as guards
import exchange_stop_backup as xstop
import stop_fill_models as sfm
import kraken_api as ka_mod
import racer_live as rl
import background_scanner as bs

PASS = FAIL = 0
lines = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        lines.append("PASS  " + name)
    else:
        FAIL += 1
        lines.append("FAIL  " + name + "  " + str(detail))


class FakeExchange:
    def __init__(self):
        self.calls = []

    def create_order(self, **kw):
        self.calls.append(("create", kw))
        return {"id": f"stop-{len(self.calls)}", "status": "open"}

    def cancel_order(self, oid, pair=None):
        self.calls.append(("cancel", oid, pair))
        return {"id": oid, "status": "canceled"}

    def fetch_order(self, oid, pair):
        self.calls.append(("fetch", oid, pair))
        return {"id": oid, "status": "filled", "filled": 2.0, "average": 94.5}


# ── 1. stop-market helper, tracking + events ────────────────────────────────
fake = FakeExchange()
kr = object.__new__(ka_mod.KrakenAPI)
kr.exchange = fake
order = kr.place_stop_market_sell("SOL/USD", 2.0, 95.0)
create = [c for c in fake.calls if c[0] == "create"][-1][1]
check("1.1 stop helper uses Kraken stop-loss type + MARKET sell",
      create["type"] == "stop-loss" and create["side"] == "sell"
      and create["amount"] == 2.0 and create["price"] == 95.0
      and create["params"].get("stopLossPrice") == 95.0, create)
check("1.2 stop helper returns the exchange order", order.get("id") == "stop-1", order)
kr.cancel_stop_market_sell("stop-1", "SOL/USD")
check("1.3 cancel helper cancels by id + pair",
      any(c[0] == "cancel" and c[1] == "stop-1" and c[2] == "SOL/USD"
          for c in fake.calls), fake.calls)
repl = kr.replace_stop_market_sell("stop-old", "SOL/USD", 2.0, 96.0)
check("1.4 replace helper cancels old then places new",
      any(c[0] == "cancel" and c[1] == "stop-old" for c in fake.calls)
      and repl.get("id", "").startswith("stop-"), (fake.calls, repl))

class TrackerKraken:
    def __init__(self):
        self.placed = []
        self.replaced = []
        self.canceled = []
        self.fetched = []

    def place_stop_market_sell(self, pair, volume, stop_price):
        self.placed.append((pair, volume, stop_price))
        return {"id": f"p{len(self.placed)}", "status": "open"}

    def replace_stop_market_sell(self, old_id, pair, volume, stop_price):
        self.replaced.append((old_id, pair, volume, stop_price))
        return {"id": f"r{len(self.replaced)}", "status": "open"}

    def cancel_stop_market_sell(self, oid, pair=None):
        self.canceled.append((oid, pair))
        return {"id": oid, "status": "canceled"}

    def fetch_order(self, oid, pair):
        self.fetched.append((oid, pair))
        return {"id": oid, "status": "filled", "filled": 1.0, "average": 94.0}


tk = TrackerKraken()
rec = xstop.place_for_new_position(tk, "SOLUSD", 1.0, 95.0, "T1", now=1000)
check("1.5 new position places one full-size exchange stop",
      tk.placed == [("SOLUSD", 1.0, 95.0)] and rec and rec["order_id"] == "p1",
      (tk.placed, rec))
rec2 = xstop.replace_for_position(tk, "SOLUSD", "T1", 1.0, 96.0, now=1001)
check("1.6 stop move replaces the tracked exchange stop",
      tk.replaced and rec2 and rec2["stop_price"] == 96.0, (tk.replaced, rec2))
check("1.7 untracked/pre-deploy position is never touched",
      xstop.replace_for_position(tk, "BTCUSD", "OLD", 1.0, 90.0) is None
      and xstop.cancel_for_position(tk, "BTCUSD", "OLD") is False
      and len(tk.placed) == 1 and len(tk.canceled) == 0, (tk.placed, tk.canceled))
fill = xstop.check_stop_fill(tk, "SOLUSD", "T1", now=1002)
check("1.8 fill is observed and logged", fill and fill.get("status") == "filled",
      fill)
xstop.cancel_for_position(tk, "SOLUSD", "T1", now=1003, reason="exit")
check("1.9 normal exit cancels the tracked stop",
      tk.canceled == [("r1", "SOLUSD")], tk.canceled)
ev = [json.loads(l) for l in (_TD / "exchange_stop_events.jsonl").read_text(
    encoding="utf-8").splitlines() if l.strip()]
kinds = [e.get("event") for e in ev]
check("1.10 placement/replace/fill/cancel all have timestamps",
      all(e.get("at") for e in ev)
      and all(k in kinds for k in ("place", "replace", "fill", "cancel")),
      ev)

# ── 2. entry drift guard ────────────────────────────────────────────────────
blk, dp = guards.entry_drift_blocked(100.0, 103.5, 3.0)
check("2.1 drift over cap is blocked", blk is True and abs(dp - 3.5) < 1e-9, (blk, dp))
check("2.2 drift under cap is allowed",
      guards.entry_drift_blocked(100.0, 101.0, 3.0)[0] is False)
check("2.3 price below signal is not blocked",
      guards.entry_drift_blocked(100.0, 95.0, 3.0)[0] is False)
check("2.4 invalid prices fail open", guards.entry_drift_blocked(0, 100, 3.0)[0] is False)

st = {"open": []}
ok = rl._open_position(
    st, {"pair": "SOLUSD", "signal_ts": 1, "signal_px": 100.0,
         "trigger_px": 100.0, "expires_ts": 9999999999},
    (1800000000, 100.0, 105.0, 99.0, 105.0, 1.0),
    {}, {"family": "thrust", "stop": 0.05, "hold": 720, "goal": None,
         "push_usd": 0.1, "risk_value": 0.05},
    "1k", {"slots": 1, "start": 1000, "slot_usd": 1000},
    {"current_balance": 1000}, {}, 1800000060.0)
check("2.5 racer _open_position skips an entry drifted > DRIFT_MAX_PCT",
      ok is False and st.get("drift_skipped") == 1 and not st["open"],
      (ok, st.get("drift_skipped"), st.get("open")))
_bs_src = Path("background_scanner.py").read_text(encoding="utf-8")
check("2.6 scanner buy path calls the drift guard",
      "entry_drift_blocked(" in _bs_src and "DRIFT_MAX_PCT" in _bs_src)

# ── 3. small-profit exit floor ──────────────────────────────────────────────
check("3.1 spot: +0.20% is blocked (below 0.3385%)",
      guards.small_profit_exit_blocked(0.20, 0.3385) is True)
check("3.2 spot: +0.40% is allowed",
      guards.small_profit_exit_blocked(0.40, 0.3385) is False)
check("3.3 contest: +0.20% is allowed (0% trading fees)",
      guards.small_profit_exit_blocked(0.20, 0.0) is False)
check("3.4 loss cut (-1%) is never blocked",
      guards.small_profit_exit_blocked(-1.0, 0.3385) is False)
check("3.5 stops are never blocked by the floor",
      guards.small_profit_exit_blocked(0.20, 0.3385, exit_kind="stop",
                                       is_stop=True) is False
      and guards.small_profit_exit_blocked(
          0.20, 0.3385, reason="STOPPED OUT — down $30", is_stop=True) is False)
check("3.6 death-line watch is never blocked by the floor",
      guards.small_profit_exit_blocked(0.20, 0.3385,
                                       reason="GET OUT — DEATH-LINE EXIT WATCH",
                                       is_death_line=True) is False)

# Racer time exit at +0.20% with a spot floor is blocked and the position stays open.
os.environ["SCOUT_EXIT_FLOOR_RT_PCT"] = "0.3385"
pos = {"pair": "SOL/USD", "trade_id": "BUY:SOL-1", "entry_ts": 1800000000,
       "entry_price": 100.0, "notional": 1000.0, "remaining_frac": 1.0,
       "steps_done": [], "exit_legs": [], "stop_px": 90.0, "last_bar_ts": 0,
       "plan": [], "buy_push_queued": True}
state = {"open": [pos]}
setting = {"family": "thrust", "goal": 0.05, "stop": 0.10, "hold": 1,
           "risk_value": 0.05, "params": {"mins": 24, "mv": 0.02}}
bar = (1800000120, 100.0, 100.3, 99.9, 100.2, 1.0)
rl._advance_open(state, setting, {"SOLUSD": bar, "SOL/USD": bar},
                 1800000120, 1800000180.0, push_figure=100.0,
                 trend_exchange=None, allow_trend=False, account=None, con=None)
check("3.7 racer blocks a small-profit time exit and keeps the trade open",
      len(state.get("open") or []) == 1
      and state["open"][0].get("close_kind") is None
      and int(state.get("small_profit_exit_blocked") or 0) == 1,
      (state.get("open"), state.get("small_profit_exit_blocked")))

# A stop at the same positive gain is NEVER blocked: it closes the trade.
pos_stop = dict(pos)
pos_stop.update({"entry_ts": 1800000000, "entry_price": 100.0,
                 "stop_px": 100.2, "stop_pct": 0.05, "stop": 0.05,
                 "trade_id": "BUY:SOL-2", "last_bar_ts": 0})
state_stop = {"open": [pos_stop]}
bar_stop = (1800000060, 100.0, 100.3, 100.1, 100.1, 1.0)
try:
    rl._advance_open(state_stop, setting, {"SOLUSD": bar_stop, "SOL/USD": bar_stop},
                     1800000060, 1800000120.0, push_figure=100.0,
                     trend_exchange=None, allow_trend=False, account=None, con=None)
    check("3.8 racer stop exit still closes even when gain is below cost",
          state_stop.get("open") == [] and pos_stop.get("close_kind") == "stop",
          (state_stop.get("open"), pos_stop.get("close_kind"),
           pos_stop.get("small_profit_blocks")))
except Exception as exc:
    check("3.8 racer stop exit still closes even when gain is below cost",
          False, exc)
finally:
    os.environ.pop("SCOUT_EXIT_FLOOR_RT_PCT", None)

# Push-only plan text carries the stop price.
sell_txt = rl.format_sell_step_push("SOLUSD", 54.41, 996.46, "time", None, 1.0,
                                    last_px=54.50, stop=0.05, hold=720)
check("3.9 racer sell push carries stop price", "Stop price" in sell_txt, sell_txt)
buy_txt = bs._buy_push_text("SOL/USD", {"bridge_payload": {"stop_loss": 95.0},
                                       "rules": []})
check("3.10 scanner buy push carries stop price", "stop 95" in buy_txt, buy_txt)

# ── 4. twin stop-fill models ────────────────────────────────────────────────
_lags = [sfm.polled_lag_minutes(seed_text=f"twin-lag-{i}") for i in range(300)]
check("4.1 polled lag uses measured 5-18 min range",
      min(_lags) >= 5 and max(_lags) <= 18 and set(_lags) <= {5, 18},
      sorted(set(_lags)))
check("4.2 polled lag sample median is 18 min",
      sorted(_lags)[len(_lags) // 2] == 18 and
      sorted(sfm.POLLED_LAG_SAMPLES_MIN)[len(sfm.POLLED_LAG_SAMPLES_MIN) // 2] == 18,
      sorted(sfm.POLLED_LAG_SAMPLES_MIN))
check("4.3 polled lag is deterministic with a seed",
      sfm.polled_lag_minutes(seed_text="abc") == sfm.polled_lag_minutes(seed_text="abc"))
check("4.4 polled stop fill is the detection bar close, not the stop price",
      abs(sfm.polled_stop_fill_price(92.5, 95.0) - 92.5) < 1e-12
      and not sfm.is_exact_stop_fill(92.5, 95.0))
_ex = sfm.exchange_stop_fill_price(100.0, 101.0, 94.0, 96.0, 95.0)
check("4.5 exchange stop-market fill pays slippage below the trigger",
      _ex < 95.0 and abs(_ex - 95.0 * (1.0 - sfm.EXCHANGE_STOP_SLIPPAGE_PCT / 100.0)) < 1e-12,
      _ex)
_gap = sfm.exchange_stop_fill_price(90.0, 91.0, 89.0, 90.5, 95.0)
check("4.6 exchange stop gap fills from the open minus slippage",
      _gap < 90.0 and abs(_gap - 90.0 * (1.0 - sfm.EXCHANGE_STOP_SLIPPAGE_PCT / 100.0)) < 1e-12,
      _gap)
check("4.7 neither stop model ever assumes an exact stop-price fill",
      not sfm.is_exact_stop_fill(_ex, 95.0)
      and not sfm.is_exact_stop_fill(_gap, 95.0)
      and not sfm.is_exact_stop_fill(sfm.polled_stop_fill_price(95.0, 95.0), 95.0))
check("4.8 stop breach helper catches open and low breaches",
      sfm.stop_level_breached(94.0, 96.0, 95.0) is True
      and sfm.stop_level_breached(100.0, 94.9, 95.0) is True
      and sfm.stop_level_breached(100.0, 96.0, 95.0) is False)
_st = sfm.lag_stats_from_counters({"stop_lag_min_5": 1, "stop_lag_min_18": 5})
check("4.9 stop lag summary reports median 18 min",
      _st.get("n") == 6 and _st.get("median_min") == 18.0
      and _st.get("min_min") == 5 and _st.get("max_min") == 18, _st)

print("\n".join(lines))
print(f"\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
