"""Paper-only live watcher for the best stop-protected passive-bid row.

Best row from Job 1: X=3.0% below previous close, target +2.0%, hold 480 min,
stop -5.0%, one position at a time, 90-minute... no cooldown (not in the rule),
$100 paper ticket, 0.80% round-trip bot fee and 0.40% contest fee recorded.

This watcher:
  * reads PUBLIC Kraken 1m OHLC only (no keys, no orders, no account calls);
  * never imports or touches the live bot or contest;
  * never sends a phone push or any notification;
  * records its resting bids in state.json only;
  * appends fills and exits to one JSONL ledger;
  * is restart-safe: state.json holds the last closed minute, prior closes,
    and any open paper trade; missed closed minutes are replayed in order.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BOT = Path(__file__).resolve().parent
sys.path.insert(0, str(BOT))
from passive_bid_paper import (  # noqa: E402
    COINS, TICKS, FEE_BOT_RT_PCT, FEE_CONTEST_RT_PCT, FIXED_TICKET,
)

DIR = BOT / "paper_passive_watcher"
STATE_PATH = DIR / "state.json"
LEDGER_PATH = DIR / "ledger.jsonl"
LOG_PATH = DIR / "watcher.log"

X_PCT = 3.0
TARGET_PCT = 2.0
HOLD_MIN = 480
STOP_PCT = 5.0
SLOTS = 1
PAIR_URL = "https://api.kraken.com/0/public/OHLC"

SEEN_LEDGER_KEYS: set[str] = set()


def utc_iso(ts: int) -> str:
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(msg: str) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    line = f"{now_iso()} {msg}\n"
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())


def save_state(state: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = DIR / "state.json.tmp"
    data = json.dumps(state, indent=2, sort_keys=True) + "\n"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, STATE_PATH)


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return None


def load_seen_keys() -> None:
    SEEN_LEDGER_KEYS.clear()
    if not LEDGER_PATH.exists():
        return
    with open(LEDGER_PATH, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
                if "event" in ev and "trade_id" in ev:
                    SEEN_LEDGER_KEYS.add(f"{ev['event']}:{ev['trade_id']}")
            except Exception:
                continue


def ledger_append(ev: dict) -> None:
    """Append one event, idempotent by (event, trade_id) for crash restarts."""
    key = f"{ev['event']}:{ev['trade_id']}"
    if key in SEEN_LEDGER_KEYS:
        return
    DIR.mkdir(parents=True, exist_ok=True)
    with open(LEDGER_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(ev, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    SEEN_LEDGER_KEYS.add(key)


def fetch_ohlc(pair: str) -> dict[int, tuple[float, float, float, float]]:
    url = PAIR_URL + "?" + urllib.parse.urlencode(
        {"pair": pair, "interval": 1})
    req = urllib.request.Request(
        url, headers={"User-Agent": "paper-passive-bid-watcher/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        doc = json.load(resp)
    if doc.get("error"):
        raise RuntimeError(f"Kraken OHLC error for {pair}: {doc['error']}")
    result = doc.get("result") or {}
    keys = [k for k in result if k != "last"]
    if not keys:
        raise RuntimeError(f"Kraken OHLC no rows for {pair}")
    out = {}
    for row in result[keys[0]]:
        out[int(row[0])] = (float(row[1]), float(row[2]),
                            float(row[3]), float(row[4]))
    return out


def fetch_all() -> dict[str, dict[int, tuple[float, float, float, float]]]:
    allrows = {}
    for i, c in enumerate(COINS):
        allrows[c] = fetch_ohlc(c)
        if i < len(COINS) - 1:
            time.sleep(0.12)
    return allrows


def common_latest_complete(allrows, now_sec: int) -> int | None:
    """Latest minute closed across all 13 coins."""
    cutoff = (now_sec // 60) * 60 - 60
    latest = []
    for c in COINS:
        ts = [t for t in allrows[c] if t <= cutoff]
        if not ts:
            return None
        latest.append(max(ts))
    return min(latest)


def make_bid(prev_close: float, c: str) -> float:
    tick = TICKS[c]
    raw = prev_close * (1.0 - X_PCT / 100.0)
    bid = (int(raw / tick + 1e-9)) * tick
    # Round away binary noise to the tick grid so JSON/API prices are clean.
    return round(bid, 12)


def process_minute(state: dict, ts: int, bars: dict[str, tuple]) -> None:
    """Process one closed minute: exits first if a trade was open, otherwise
    record resting bids and take the first tick-through fill in coin order."""
    prev_closes = state["last_closes"]
    open_trade = state.get("open_trade")
    minute_utc = utc_iso(ts)
    current_bids = {}
    fill_event = None

    if open_trade is not None:
        tr = open_trade
        c = tr["coin"]
        o, h, l, cl = bars[c]
        tol_t = 1e-12 * max(1.0, abs(tr["target_price"]))
        tol_s = 1e-12 * max(1.0, abs(tr["stop_price"]))
        stop_hit = l <= tr["stop_price"] + tol_s
        target_hit = h >= tr["target_price"] - tol_t
        exit_px = None
        reason = None
        if stop_hit:
            exit_px = min(o, tr["stop_price"])
            reason = "stop"
        elif target_hit:
            exit_px = max(o, tr["target_price"])
            reason = "target"
        elif ts >= tr["time_exit_minute_ts"]:
            exit_px = cl
            reason = "time"
        if reason is not None:
            gross = (exit_px / tr["entry_price"] - 1.0) * 100.0
            net80 = gross - FEE_BOT_RT_PCT
            net40 = gross - FEE_CONTEST_RT_PCT
            hold = int(round((ts - tr["entry_minute_ts"]) / 60.0))
            exit_ev = {
                "event": "exit",
                "trade_id": tr["trade_id"],
                "coin": c,
                "entry_minute_utc": tr["entry_minute_utc"],
                "entry_price": tr["entry_price"],
                "exit_minute_ts": int(ts),
                "exit_minute_utc": minute_utc,
                "exit_price": float(exit_px),
                "reason": reason,
                "hold_min": hold,
                "gross_pct": round(gross, 4),
                "net_pct_080": round(net80, 4),
                "net_pct_040": round(net40, 4),
                "result_usd_080": round(FIXED_TICKET * net80 / 100.0, 4),
                "result_usd_040": round(FIXED_TICKET * net40 / 100.0, 4),
                "recorded_utc": now_iso(),
            }
            ledger_append(exit_ev)
            state["open_trade"] = None
            state["total_closed"] = state.get("total_closed", 0) + 1
            state["realized_usd_080"] = round(
                state.get("realized_usd_080", 0.0) + exit_ev["result_usd_080"], 4)
            state["realized_usd_040"] = round(
                state.get("realized_usd_040", 0.0) + exit_ev["result_usd_040"], 4)
            log(f"EXIT #{tr['trade_id']} {c} {reason} at {exit_px:.8g} "
                f"hold={hold}m net080={net80:+.4f}% usd080={exit_ev['result_usd_080']:+.2f}")
        else:
            log(f"minute {minute_utc} bids=0 open=#{tr['trade_id']} {c}")
    else:
        # Flat: place/move the resting bid on every coin for this minute,
        # based on the previous completed minute close. Record only; no order.
        fills = []
        for c in COINS:
            o, h, l, cl = bars[c]
            pc = float(prev_closes[c])
            tick = TICKS[c]
            bid = make_bid(pc, c)
            tol = 1e-12 * max(1.0, abs(bid))
            tick_through = bid - tick
            filled = l <= tick_through + tol
            current_bids[c] = {
                "prev_close": pc,
                "bid": bid,
                "tick": tick,
                "one_tick_through": round(tick_through, 12),
                "minute_low": l,
                "fill": bool(filled),
            }
            if filled:
                fills.append((c, min(o, bid), bid, pc, l))
        if fills:
            # One position at a time: first coin in COINS order wins.
            c, entry_px, bid, pc, low = fills[0]
            tid = int(state.get("next_trade_id", 1))
            state["next_trade_id"] = tid + 1
            time_exit_ts = ts + HOLD_MIN * 60
            trade = {
                "trade_id": tid,
                "coin": c,
                "entry_minute_ts": int(ts),
                "entry_minute_utc": minute_utc,
                "prev_close": pc,
                "bid": bid,
                "tick": TICKS[c],
                "one_tick_through": round(bid - TICKS[c], 12),
                "minute_low": low,
                "entry_price": float(entry_px),
                "target_pct": TARGET_PCT,
                "target_price": float(entry_px * (1.0 + TARGET_PCT / 100.0)),
                "stop_pct": STOP_PCT,
                "stop_price": float(entry_px * (1.0 - STOP_PCT / 100.0)),
                "hold_min": HOLD_MIN,
                "time_exit_minute_ts": int(time_exit_ts),
                "time_exit_minute_utc": utc_iso(time_exit_ts),
                "ticket_usd": FIXED_TICKET,
                "status": "open",
            }
            fill_ev = {
                "event": "fill",
                "trade_id": tid,
                "coin": c,
                "entry_minute_ts": int(ts),
                "entry_minute_utc": minute_utc,
                "prev_close": pc,
                "bid": bid,
                "tick": TICKS[c],
                "one_tick_through": round(bid - TICKS[c], 12),
                "minute_low": low,
                "entry_price": float(entry_px),
                "target_pct": TARGET_PCT,
                "target_price": trade["target_price"],
                "stop_pct": STOP_PCT,
                "stop_price": trade["stop_price"],
                "hold_min": HOLD_MIN,
                "time_exit_minute_utc": trade["time_exit_minute_utc"],
                "fee_rt_pct_bot": FEE_BOT_RT_PCT,
                "fee_rt_pct_contest": FEE_CONTEST_RT_PCT,
                "status": "open",
                "recorded_utc": now_iso(),
            }
            ledger_append(fill_ev)
            state["open_trade"] = trade
            state["total_fills"] = state.get("total_fills", 0) + 1
            log(f"FILL #{tid} {c} at {entry_px:.8g} bid={bid:.8g} "
                f"low={low:.8g} target={trade['target_price']:.8g} "
                f"stop={trade['stop_price']:.8g} time_exit={trade['time_exit_minute_utc']}")
        else:
            log(f"minute {minute_utc} bids={len(current_bids)} fills=0")

    state["current_bids"] = current_bids
    state["current_bids_utc"] = minute_utc
    state["last_closes"] = {c: float(bars[c][3]) for c in COINS}
    state["last_processed_ts"] = int(ts)
    state["last_processed_minute_utc"] = minute_utc
    state["minutes_processed"] = int(state.get("minutes_processed", 0)) + 1
    if not state.get("first_recorded_minute_utc"):
        state["first_recorded_minute_utc"] = minute_utc
    state["updated_utc"] = now_iso()
    save_state(state)


def init_state(allrows, latest_complete: int) -> dict:
    last_closes = {c: allrows[c][latest_complete][3] for c in COINS}
    state = {
        "mode": "paper_only_no_orders_no_notifications",
        "strategy": "passive_limit_bid",
        "x_pct": X_PCT,
        "target_pct": TARGET_PCT,
        "hold_min": HOLD_MIN,
        "stop_pct": STOP_PCT,
        "slots": SLOTS,
        "coins": COINS,
        "ticks": TICKS,
        "ticket_usd": FIXED_TICKET,
        "fee_rt_pct_bot": FEE_BOT_RT_PCT,
        "fee_rt_pct_contest": FEE_CONTEST_RT_PCT,
        "ledger_path": str(LEDGER_PATH),
        "started_utc": now_iso(),
        "initialized_from_completed_minute_utc": utc_iso(latest_complete),
        "last_processed_ts": latest_complete,
        "last_processed_minute_utc": utc_iso(latest_complete),
        "last_closes": last_closes,
        "first_recorded_minute_utc": None,
        "minutes_processed": 0,
        "next_trade_id": 1,
        "total_fills": 0,
        "total_closed": 0,
        "realized_usd_080": 0.0,
        "realized_usd_040": 0.0,
        "open_trade": None,
        "current_bids": {},
    }
    save_state(state)
    return state


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    # Keep one ledger path present even before the first fill.
    LEDGER_PATH.touch(exist_ok=True)
    load_seen_keys()
    state = load_state()
    if state is None:
        log("startup: no state; fetching initial completed minute")
        while True:
            try:
                allrows = fetch_all()
                now_sec = int(time.time())
                lc = common_latest_complete(allrows, now_sec)
                if lc is None:
                    raise RuntimeError("no common completed minute")
                state = init_state(allrows, lc)
                log(f"initialized from completed minute {utc_iso(lc)}; "
                    f"first recorded minute will be {utc_iso(lc + 60)}")
                break
            except Exception as exc:
                log(f"init error: {exc!r}; retrying in 10s")
                time.sleep(10)
    else:
        log("startup: resumed from state last_processed="
            f"{state.get('last_processed_minute_utc')}")

    # Main loop: fetch, catch up any closed minutes, then sleep until the next
    # minute is closed and settled (5s after boundary).
    while True:
        try:
            allrows = fetch_all()
            now_sec = int(time.time())
            latest = common_latest_complete(allrows, now_sec)
            if latest is None:
                time.sleep(5)
                continue
            t = int(state["last_processed_ts"]) + 60
            processed_any = False
            while t <= latest:
                missing = [c for c in COINS if t not in allrows[c]]
                if missing:
                    log(f"minute {utc_iso(t)} missing on {missing}; wait")
                    break
                bars = {c: allrows[c][t] for c in COINS}
                process_minute(state, t, bars)
                processed_any = True
                t += 60
            if processed_any:
                # next target minute is state.last_processed_ts + 60
                pass
            target_close = int(state["last_processed_ts"]) + 60
            now_sec = int(time.time())
            sleep_s = (target_close + 60 + 5) - now_sec
            if sleep_s > 0:
                time.sleep(sleep_s)
            else:
                time.sleep(2)
        except Exception as exc:
            log(f"loop error: {exc!r}; retrying in 8s")
            time.sleep(8)


if __name__ == "__main__":
    main()
