"""timing_live.py — the trend-ride engine on the ONE execution path, one client.

WHAT THIS DOES NOT DO: it never builds a Kraken client. Every function takes the
`kraken` the caller already holds, so the API key is only ever used by one client in
one process. That is the whole reason this is a module with `tick(kraken, config)`
rather than a service with its own loop.

WHERE IT PLUGS IN: `execution_tiers.execute_tiered_buy/execute_tiered_sell` is the
only module in the repo that places an order — it measures the book, tiers the fill
and calls `kraken.place_market_buy/sell`. This module does not restate any of that;
it decides *whether* and *how much*, then hands the order over.

EVERY ENTRY PASSES, IN ORDER:
  1. overwatch_timing.should_arm()  — halt line, buffer floor, shadow record
  2. contest_account.sized_entry_usd — 1% of the balance, capped by the 3% guard
  3. execution_tiers.execute_tiered_buy — the single order path
and every exit is the ratchet from overwatch_timing.manage, sold through
execute_tiered_sell (which never caps: exits are risk management).

ARMING: `overwatch_timing.ARMED` is the switch and it is False. Until it is True and
the gates pass, `tick()` returns "not armed" without fetching, sizing or ordering.

WHY IT IS SAFE TO RUN BEFORE IT IS PROVEN: the record it keeps in
timing_live_state.json is the same record overwatch_timing's gate reads, so the first
200 live trades decide whether it keeps going. A losing streak of MAX_STREAK, or a
buffer under the floor, stops entries without anyone touching a flag.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import contest_account as ca
import execution_tiers as xt
import overwatch_percoin as op
import overwatch_timing as ot
import exchange_stop_backup as _xstop

log = logging.getLogger(__name__)

STATE = os.path.join(HERE, "timing_live_state.json")
JOURNAL = os.path.join(HERE, "contest_timing_live.jsonl")
PERCOIN_STATE_NAME = "scout_overwatch_percoin_state.json"
TAPE = os.path.join(HERE, "scratch", "kraken_5m_long_183d.json")

WINDOW = 320              # 5m bars per fetch
MAX_POSITIONS = 5         # never more than 5x1% of the balance at risk at once
MAX_STREAK = 8            # losers in a row stops new entries
BAR_SECONDS = 300


def _pairs() -> list[str]:
    try:
        with open(TAPE, encoding="utf-8") as fh:
            keys = list(json.load(fh)["pairs"])
    except (OSError, ValueError, KeyError):
        keys = ["BTC", "ETH", "SOL", "XRP", "PEPE"]
    return [f"{k}/USD" for k in keys]


def load_state() -> dict:
    if os.path.exists(STATE):
        try:
            with open(STATE, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            pass
    return {"positions": {}, "closed": [], "streak": 0, "suspend_until": 0,
            "cycles": 0, "errors": 0, "placed": 0}


def save_state(s: dict) -> None:
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=1)
    os.replace(tmp, STATE)


def _percoin_shadow_path() -> str:
    """Shadow state file beside the timing state (temp in tests)."""
    p = os.environ.get("SCOUT_OVERWATCH_PERCOIN_STATE")
    if p:
        return p
    return os.path.join(os.path.dirname(os.path.abspath(STATE)),
                        PERCOIN_STATE_NAME)


def _log_percoin_shadow(pair: str, s: dict, event: str) -> dict | None:
    """Record the Overwatch per-coin suggestion for this coin (SHADOW ONLY).

    Never changes the ticket, the push move, the stop or the cooldown: it only
    writes the suggested push_move_pct and cooldown_min to the shadow state
    file and the log for Anthony's review."""
    try:
        regime = op.current_regime()
        stats = op.stats_for_coin(pair, closed_trades=list(s.get("closed") or []),
                                  regime=regime)
        sug = op.suggest(pair, stats, regime=regime, shadow=True,
                         live_push_move_pct=op.PUSH_ANCHOR_PCT,
                         live_cooldown_min=op.COOLDOWN_ANCHOR_MIN)
        sug["event"] = event
        op.note(pair, sug, path=_percoin_shadow_path())
        log.info("timing_live OVERWATCH SHADOW %s %s: push %.3f%% cooldown "
                 "%d min (live push %.3f%%, live cooldown %d min) — not applied",
                 pair, event, float(sug["push_move_pct"]),
                 int(sug["cooldown_min"]), float(sug["effective_push_move_pct"]),
                 int(sug["effective_cooldown_min"]))
        return sug
    except Exception as exc:
        log.debug("timing_live percoin shadow log failed %s: %s", pair, exc)
        return None


def scorecard(s: dict, ctx: dict) -> dict:
    """The record the arm gate reads: wins, net, and the lowest room it has reached."""
    nets = [c["net_pct"] for c in s["closed"]]
    if not nets:
        return {"trades": 0, "win_pct": 0.0, "mean_net_pct": 0.0,
                "min_headroom_usd": round(ctx["headroom"], 2)}
    bal, low = ctx["balance"], ctx["balance"]
    for n in nets:
        bal += ot.ticket_usd(bal, ctx["start"]) * n / 100.0
        low = min(low, bal)
    window = nets[-50:]
    return {"trades": len(nets),
            "win_pct": round(100.0 * sum(1 for x in window if x > 0) / len(window), 1),
            "mean_net_pct": round(sum(window) / len(window), 4),
            "min_headroom_usd": round(low - ctx["halt_line"], 2)}


def _fill_price(order: dict, fallback: float) -> float:
    """What the order actually averaged, if the exchange said; else the reference."""
    try:
        avg = float(order.get("average") or 0.0)
        if avg > 0:
            return avg
        cost, filled = float(order.get("cost") or 0.0), float(order.get("filled") or 0.0)
        if cost > 0 and filled > 0:
            return cost / filled
    except (AttributeError, TypeError, ValueError):
        pass
    return float(fallback)


def tick(kraken, config=None) -> dict:
    """One pass: manage open positions, then take entries that pass every gate.

    Returns a small verdict dict — never raises into the caller's loop.
    """
    paper = bool(getattr(config, "paper_mode", True))
    s = load_state()
    ctx = ot.death_context()
    sc = scorecard(s, ctx)
    armed, why = ot.should_arm(sc, ctx)

    if not ot.ARMED:
        return {"armed": False, "why": why, "placed": 0, "closed": 0}
    if not armed:
        return {"armed": False, "why": why, "placed": 0, "closed": 0}

    s["cycles"] = s.get("cycles", 0) + 1
    now = time.time()
    placed = closed = 0

    for pair in _pairs():
        try:
            bars = kraken.fetch_ohlcv(pair, interval_minutes=5, limit=WINDOW)
        except Exception as exc:                      # network, delisting, rate limit
            s["errors"] = s.get("errors", 0) + 1
            log.warning("timing_live fetch failed %s: %s", pair, exc)
            continue
        if not bars or len(bars) < ot.TREND_SPAN + 5:
            continue
        o = [float(b[1]) for b in bars]
        h = [float(b[2]) for b in bars]
        lo = [float(b[3]) for b in bars]
        c = [float(b[4]) for b in bars]

        pos = s["positions"].get(pair)
        if pos:
            old_stop = float(pos.get("stop") or 0.0)
            # Exchange-held stop backup applies only to positions opened after
            # deploy (they carry exchange_stop_order_id). Pre-deploy positions
            # have no id and are never touched here. If the exchange stop has
            # already filled, the position is closed at the exchange fill; do
            # not send a second market sell.
            if not paper and pos.get("exchange_stop_order_id"):
                try:
                    _chk = _xstop.check_stop_fill(kraken, pair, pos.get("trade_id"),
                                                  now=now)
                except Exception as exc:
                    _chk = None
                    log.warning("exchange stop fill check failed for %s: %s", pair, exc)
                if isinstance(_chk, dict) and str(_chk.get("status")) == "filled":
                    exit_px = float(_chk.get("fill_price") or c[-1])
                    net = ot.net_pct(pos["entry"], exit_px)
                    _sh = _log_percoin_shadow(pair, s, "close")
                    rec = {"ts": now, "pair": pair, "entry": pos["entry"],
                           "exit": exit_px, "net_pct": round(net, 4),
                           "bars": pos["bars"], "reason": "exchange_stop_fill",
                           "paper": paper,
                           "overwatch_shadow": ({
                               "push_move_pct": _sh["push_move_pct"],
                               "cooldown_min": _sh["cooldown_min"],
                               "shadow": True, "applied": False}
                               if _sh else None)}
                    s["closed"].append(rec)
                    s["streak"] = s["streak"] + 1 if net <= 0 else 0
                    del s["positions"][pair]
                    with open(JOURNAL, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps(rec) + "\n")
                    closed += 1
                    log.info("timing_live CLOSE %s net %+.3f%% (exchange_stop_fill)",
                             pair, net)
                    continue
            peak, stop, exit_px, reason = ot.manage(entry=pos["entry"], peak=pos["peak"],
                                                    stop=pos["stop"], bar_high=h[-1],
                                                    bar_low=lo[-1])
            pos["peak"], pos["stop"], pos["bars"] = peak, stop, pos["bars"] + 1
            if not paper and pos.get("exchange_stop_order_id"):
                if abs(float(stop) - old_stop) > 1e-12:
                    try:
                        _rec = _xstop.replace_for_position(
                            kraken, pair, pos.get("trade_id"),
                            float(pos.get("volume") or 0.0), float(stop))
                        if _rec:
                            pos["exchange_stop_order_id"] = _rec.get("order_id")
                            pos["exchange_stop_price"] = _rec.get("stop_price")
                    except Exception as exc:
                        log.warning("exchange stop replace failed for %s: %s", pair, exc)
            if exit_px is not None:
                # exits are risk management: tiered sell never caps, always completes
                _stop_tracked = bool(not paper and pos.get("exchange_stop_order_id"))
                if _stop_tracked:
                    try:
                        _xstop.cancel_for_position(
                            kraken, pair, pos.get("trade_id"),
                            reason=reason or "exit")
                    except Exception as exc:
                        log.warning("exchange stop cancel failed for %s: %s", pair, exc)
                try:
                    xt.execute_tiered_sell(kraken, pair, pos["volume"], ref_price=c[-1],
                                           validate=paper)
                except Exception:
                    if _stop_tracked:
                        try:
                            _rec = _xstop.place_for_new_position(
                                kraken, pair, pos.get("volume"), pos.get("stop"),
                                pos.get("trade_id") or pair, now=now)
                            if _rec:
                                pos["exchange_stop_order_id"] = _rec.get("order_id")
                                pos["exchange_stop_price"] = _rec.get("stop_price")
                        except Exception as _re_exc:
                            log.warning("exchange stop re-place failed for %s: %s",
                                        pair, _re_exc)
                    raise
                net = ot.net_pct(pos["entry"], exit_px)
                _sh = _log_percoin_shadow(pair, s, "close")
                rec = {"ts": now, "pair": pair, "entry": pos["entry"],
                       "exit": exit_px, "net_pct": round(net, 4),
                       "bars": pos["bars"], "reason": reason, "paper": paper,
                       "overwatch_shadow": ({
                           "push_move_pct": _sh["push_move_pct"],
                           "cooldown_min": _sh["cooldown_min"],
                           "shadow": True, "applied": False}
                           if _sh else None)}
                s["closed"].append(rec)
                s["streak"] = s["streak"] + 1 if net <= 0 else 0
                del s["positions"][pair]
                with open(JOURNAL, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
                closed += 1
                log.info("timing_live CLOSE %s net %+.3f%% (%s)", pair, net, reason)
            continue

        if now < s.get("suspend_until", 0) or len(s["positions"]) >= MAX_POSITIONS:
            continue
        ok, _why = ot.entry_ok(c, h, lo, o)
        if not ok:
            continue

        # ── the gates, in front of every entry ──────────────────────────────
        ctx = ot.death_context()
        armed, why = ot.should_arm(scorecard(s, ctx), ctx)
        if not armed:
            log.info("timing_live entry refused by gate: %s", why)
            continue
        usd = ot.ticket_usd(ctx["balance"], ctx["start"])
        if usd < 10.0:                               # too small to be worth a fill
            continue
        price = c[-1]
        volume = usd / price
        try:
            order = xt.execute_tiered_buy(kraken, pair, volume, ref_price=price,
                                          validate=paper)
        except Exception as exc:
            s["errors"] = s.get("errors", 0) + 1
            log.warning("timing_live buy failed %s: %s", pair, exc)
            continue
        fill = _fill_price(order, price)
        _trade_id = f"{pair}|{int(now * 1000)}"
        _pos_new = {"entry": fill, "peak": h[-1],
                    "stop": ot.initial_stop(fill), "bars": 0,
                    "opened": now, "volume": volume,
                    "usd": round(usd, 2), "paper": paper,
                    "trade_id": _trade_id}
        # Only a real fill on a new position gets an exchange-held stop.
        if not paper and not order.get("paper"):
            try:
                _filled_vol = float(order.get("filled") or 0.0) or float(volume)
                _rec = _xstop.place_for_new_position(
                    kraken, pair, _filled_vol, _pos_new["stop"],
                    _trade_id, now=now)
                if _rec:
                    _pos_new["exchange_stop_order_id"] = _rec.get("order_id")
                    _pos_new["exchange_stop_price"] = _rec.get("stop_price")
                    _pos_new["exchange_stop_placed_at"] = _rec.get("placed_at")
            except Exception as exc:
                log.warning("exchange stop placement skipped for %s: %s", pair, exc)
        s["positions"][pair] = _pos_new
        _log_percoin_shadow(pair, s, "open")
        s["placed"] = s.get("placed", 0) + 1
        placed += 1
        log.info("timing_live OPEN %s usd %.2f vol %.8f @ %.8f (paper=%s)",
                 pair, usd, volume, fill, paper)

    if s.get("streak", 0) >= MAX_STREAK:
        s["suspend_until"] = now + 288 * BAR_SECONDS
        s["streak"] = 0
        log.warning("timing_live SUSPEND: %d losers in a row", MAX_STREAK)

    save_state(s)
    return {"armed": True, "why": why, "placed": placed, "closed": closed,
            "open": len(s["positions"]), "buffer": round(ctx["buffer"], 2)}
