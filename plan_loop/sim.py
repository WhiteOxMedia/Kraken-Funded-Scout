"""One-position bar simulator for an action plan.

Costs are charged on every fill:
  fee per side (by sleeve) + slippage per side + half the coin's spread.
A plan may hold one position at a time.  A buy whose size is below the $50
ticket floor is refused.  Stops are checked before targets on the same bar.
"""
from __future__ import annotations

import math

from . import config as C


def simulate(plan: dict, tape, start_idx: int, end_idx: int,
             start_balance: float | None = None) -> dict:
    start_balance = float(plan["sleeve"] if start_balance is None else start_balance)
    start_idx = max(0, int(start_idx))
    end_idx = min(int(end_idx), tape.n_bars)
    cash = start_balance
    alloc = float(plan["alloc_frac"])
    fee_side = float(plan["fee_side_pct"])
    stop_pct = float(plan["stop_pct"]) / 100.0
    hold = int(plan["hold_bars"])
    exit_type = plan.get("exit_type", "target")
    target_pct = float(plan.get("target_pct") or 0.0)
    fade = tape.sma(int(plan["fade_ma"])) if exit_type == "fade" and plan.get("fade_ma") else None
    tide = tape.tide(plan["tide"])
    best_pair, _score = tape.entries(plan["entry_spec"])

    o, h, l, c = tape.o, tape.h, tape.l, tape.c
    ts = tape.ts
    spread = tape.spread_pct
    slip = C.SLIP_PCT_PER_SIDE
    min_ticket = C.MIN_TICKET_USD
    side_cost_pct = (fee_side + slip + spread / 2.0) / 100.0

    pos = None
    trades: list[dict] = []
    peak = start_balance
    max_dd = 0.0
    ticket_blocks = 0
    one_minus_side = 1.0 - side_cost_pct

    for i in range(start_idx, end_idx):
        exited_this_bar = False
        if pos is not None:
            p = pos["pair"]
            op, hi, lo, cl = o[p, i], h[p, i], l[p, i], c[p, i]
            exit_px = None
            reason = None
            if op <= pos["stop"]:
                exit_px, reason = op, "stop"
            elif lo <= pos["stop"]:
                exit_px, reason = pos["stop"], "stop"
            elif pos["target"] is not None and op >= pos["target"]:
                exit_px, reason = op, "target"
            elif pos["target"] is not None and hi >= pos["target"]:
                exit_px, reason = pos["target"], "target"
            elif not tide[i]:
                exit_px, reason = cl, "tide_off"
            elif fade is not None and not math.isnan(fade[p, i]) and cl < fade[p, i]:
                exit_px, reason = cl, "fade"
            elif i - pos["entry_bar"] >= hold:
                exit_px, reason = cl, "hold"
            if exit_px is not None:
                fill = exit_px * one_minus_side[p]
                proceeds = pos["qty"] * fill
                net_usd = proceeds - pos["slot"]
                net_pct = (fill / pos["entry_fill"] - 1.0) * 100.0
                trades.append({
                    "pair": tape.pairs[p],
                    "entry_bar": pos["entry_bar"],
                    "exit_bar": i,
                    "entry_ts": int(ts[pos["entry_bar"]]),
                    "exit_ts": int(ts[i]),
                    "entry_px": pos["entry_px"],
                    "exit_px": exit_px,
                    "entry_fill": pos["entry_fill"],
                    "exit_fill": fill,
                    "slot_usd": pos["slot"],
                    "net_pct": round(net_pct, 6),
                    "net_usd": round(net_usd, 6),
                    "reason": reason,
                    "bars_held": i - pos["entry_bar"],
                })
                cash += proceeds
                pos = None
                exited_this_bar = True

        # Mark-to-market equity for max drawdown.
        if pos is not None:
            mark = cash + pos["qty"] * c[pos["pair"], i]
        else:
            mark = cash
        if mark > peak:
            peak = mark
        if peak > 0:
            dd = (peak - mark) / peak * 100.0
            if dd > max_dd:
                max_dd = dd

        # Entry at this bar's OPEN (the signal came from the prior bar's close).
        if pos is None and not exited_this_bar and i > start_idx and i < end_idx - 1:
            p = int(best_pair[i])
            if p >= 0 and tide[i - 1]:
                want = cash * alloc
                if want < min_ticket:
                    ticket_blocks += 1
                else:
                    slot = min(cash, want)
                    raw = o[p, i]
                    if slot > 0 and raw > 0:
                        fill = raw * (1.0 + side_cost_pct[p])
                        qty = slot / fill
                        pos = {
                            "pair": p,
                            "entry_bar": i,
                            "entry_px": raw,
                            "entry_fill": fill,
                            "qty": qty,
                            "slot": slot,
                            "stop": raw * (1.0 - stop_pct),
                            "target": raw * (1.0 + target_pct / 100.0) if target_pct > 0 else None,
                        }
                        cash -= slot

    # Force-close any open position at the window's last close.
    if pos is not None:
        p = pos["pair"]
        fill = c[p, end_idx - 1] * one_minus_side[p]
        proceeds = pos["qty"] * fill
        net_usd = proceeds - pos["slot"]
        net_pct = (fill / pos["entry_fill"] - 1.0) * 100.0
        trades.append({
            "pair": tape.pairs[p],
            "entry_bar": pos["entry_bar"],
            "exit_bar": end_idx - 1,
            "entry_ts": int(ts[pos["entry_bar"]]),
            "exit_ts": int(ts[end_idx - 1]),
            "entry_px": pos["entry_px"],
            "exit_px": float(c[p, end_idx - 1]),
            "entry_fill": pos["entry_fill"],
            "exit_fill": fill,
            "slot_usd": pos["slot"],
            "net_pct": round(net_pct, 6),
            "net_usd": round(net_usd, 6),
            "reason": "window_end",
            "bars_held": (end_idx - 1) - pos["entry_bar"],
        })
        cash += proceeds
        pos = None

    n = len(trades)
    wins = sum(1 for t in trades if t["net_usd"] > 0)
    avg_trade = sum(t["net_pct"] for t in trades) / n if n else 0.0
    return {
        "plan_id": plan["id"],
        "sleeve": plan["sleeve"],
        "start_balance": round(start_balance, 6),
        "final_balance": round(cash, 6),
        "net_pct": round((cash / start_balance - 1.0) * 100.0, 6) if start_balance > 0 else 0.0,
        "net_usd": round(cash - start_balance, 6),
        "n_trades": n,
        "wins": wins,
        "win_rate_pct": round(wins / n * 100.0, 2) if n else 0.0,
        "avg_trade_pct": round(avg_trade, 6),
        "max_dd_pct": round(max_dd, 4),
        "ticket_blocks": ticket_blocks,
        "trades": trades,
    }
