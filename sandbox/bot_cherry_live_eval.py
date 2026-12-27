"""Exact live bot cherry-picker rule and fee-calibration search.

Reads the shared 13-coin 1-minute test tapes read-only.  Writes one result
file.  Changes no live setting, bot file, or book.

Exact live rule (bot cherry_picker.py + gearbox.GEAR_ONE + config):
  * 13 contest coins
  * BTC 15m completed close above rising 20-period EMA
  * strongest coin up >= +2.50% over the last 24 minutes
  * one open trade at a time; same-coin duplicate-buy cooldown 90 min
  * entry at signal-minute close
  * stop -1.25% checked before goal +2.60%
  * time stop 180 minutes, no trail
  * ticket = 35% of available cash; buys blocked when cash < $50
  * close-based exits (live tick checks current price)

Fee: flat round-trip fee charged on the ticket (1.60%, 1.80%, 0.80% cases).
No spread is added unless explicitly requested.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD",
         "ZECUSD"]
COINS_FRONT = COINS  # race_bars.npz uses the same 13 coins

# Exact live rule
LIVE = dict(entry_move_pct=2.50, goal_pct=2.60, stop_pct=1.25,
            hold_min=180, trade_pct=0.35, min_cash_usd=50.0,
            cooldown_min=90)

DAYS_BACK = 224
DAYS_FRONT = 130


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_tape(name: str, days: int):
    z = np.load(ROOT / name)
    T = int(days) * 1440
    bars = {c: {k: z[f"{c}_{k}"][:T].astype(np.float64) for k in "OHLC"}
            for c in COINS}
    return bars, T


def btc_gate(bars, T, period=20, interval=15):
    """Bot gate at every minute: completed BTC 15m close > rising EMA20."""
    btc_c = bars["BTCUSD"]["C"]
    nb = T // interval
    bclose = btc_c[interval - 1:nb * interval:interval]
    ema = np.full(nb, np.nan)
    if nb >= period:
        ema[period - 1] = float(np.mean(bclose[:period]))
        k = 2.0 / (period + 1.0)
        for i in range(period, nb):
            ema[i] = (bclose[i] - ema[i - 1]) * k + ema[i - 1]
    ok_bucket = np.zeros(nb, dtype=bool)
    if nb > period:
        ok_bucket[period:] = ((bclose[period:] > ema[period:])
                              & (ema[period:] > ema[period - 1:-1]))
    minutes = np.arange(T)
    bucket = minutes // interval - 1
    valid = bucket >= 0
    gate = np.zeros(T, dtype=bool)
    gate[valid] = ok_bucket[bucket[valid]]
    return gate


def move_matrix(bars, T, lookback=24):
    mv = np.full((len(COINS), T), -1e9, dtype=np.float64)
    for i, c in enumerate(COINS):
        cc = bars[c]["C"]
        if T > lookback:
            mv[i, lookback:] = (cc[lookback:] / cc[:-lookback] - 1.0) * 100.0
    return mv


def outcome_close(bars, coin, t, stop_pct, goal_pct, hold_min,
                  end_t=None, entry_price=None):
    """Close-based exit, stop checked first, hold in minutes."""
    C = bars[coin]["C"]
    T = len(C)
    px = float(C[t] if entry_price is None else entry_price)
    if not math.isfinite(px) or px <= 0 or t + 1 >= T:
        return None
    last = min(t + int(hold_min), T - 1)
    if end_t is not None:
        last = min(last, int(end_t) - 1)
    if last <= t:
        return None
    stop_px = px * (1.0 - stop_pct / 100.0)
    goal_px = px * (1.0 + goal_pct / 100.0)
    for j in range(t + 1, last + 1):
        cl = float(C[j])
        if cl <= stop_px:
            return dict(exit_t=j, exit_px=cl, gross_pct=(cl / px - 1.0) * 100.0,
                        reason="stop", hold=j - t)
        if cl >= goal_px:
            return dict(exit_t=j, exit_px=cl, gross_pct=(cl / px - 1.0) * 100.0,
                        reason="goal", hold=j - t)
    cl = float(C[last])
    return dict(exit_t=last, exit_px=cl, gross_pct=(cl / px - 1.0) * 100.0,
                reason="time" if last == t + int(hold_min) else "open_at_end",
                hold=last - t)


def simulate(bars, gate, mv, start_t, end_t, fee_rt_pct,
             entry_move_pct=2.50, goal_pct=2.60, stop_pct=1.25,
             hold_min=180, trade_pct=0.35, min_cash_usd=50.0,
             cooldown_min=90, coin_idx=None, start_cash=379.39):
    """Exact live-style portfolio simulation on [start_t, end_t)."""
    if coin_idx is None:
        coin_idx = list(range(len(COINS)))
    coin_idx = list(coin_idx)
    cash = float(start_cash)
    last_buy = {}
    trades = []
    t = int(start_t)
    while t < int(end_t):
        if cash < float(min_cash_usd):
            break
        if not bool(gate[t]):
            t += 1
            continue
        best_i, best_m = -1, -1e9
        for i in coin_idx:
            m = float(mv[i, t])
            if m > best_m:
                best_m, best_i = m, i
        if best_i < 0 or best_m < float(entry_move_pct) - 1e-9:
            t += 1
            continue
        coin = COINS[best_i]
        lb = last_buy.get(coin)
        if lb is not None and t - lb < int(cooldown_min):
            t += 1
            continue
        out = outcome_close(bars, coin, t, stop_pct, goal_pct, hold_min,
                            end_t=end_t)
        if out is None:
            t += 1
            continue
        ticket = cash * float(trade_pct)
        net_pct = out["gross_pct"] - float(fee_rt_pct)
        pnl_usd = ticket * net_pct / 100.0
        cash += pnl_usd
        trades.append(dict(
            coin=coin, entry_t=int(t), exit_t=int(out["exit_t"]),
            entry=round(float(bars[coin]["C"][t]), 8),
            exit=round(float(out["exit_px"]), 8),
            move_pct=round(best_m, 4), gross_pct=round(out["gross_pct"], 4),
            net_pct=round(net_pct, 4), net_usd=round(pnl_usd, 4),
            ticket_usd=round(ticket, 4), cash_after=round(cash, 4),
            reason=out["reason"], hold_min=int(out["hold"]),
        ))
        last_buy[coin] = int(t)
        t = int(out["exit_t"]) + 1
    return trades, cash


def stats(trades, fee_rt_pct, goal_pct, stop_pct, start_cash):
    n = len(trades)
    if n == 0:
        return dict(
            trades=0, wins=0, losses=0, win_rate_pct=0.0,
            breakeven_win_rate_pct=round((stop_pct + fee_rt_pct)
                                         / (goal_pct + stop_pct) * 100.0, 2),
            mean_net_pct=0.0, mean_net_usd=0.0, total_net_usd=0.0,
            final_cash=round(start_cash, 2),
            exit_reasons={}, avg_hold_min=0.0,
        )
    nets = [x["net_pct"] for x in trades]
    usds = [x["net_usd"] for x in trades]
    wins = sum(1 for x in nets if x > 0)
    reasons = {}
    for x in trades:
        reasons[x["reason"]] = reasons.get(x["reason"], 0) + 1
    return dict(
        trades=n, wins=wins, losses=n - wins,
        win_rate_pct=round(100.0 * wins / n, 2),
        breakeven_win_rate_pct=round((stop_pct + fee_rt_pct)
                                     / (goal_pct + stop_pct) * 100.0, 2),
        mean_net_pct=round(sum(nets) / n, 4),
        mean_net_usd=round(sum(usds) / n, 4),
        total_net_usd=round(sum(usds), 2),
        final_cash=round(start_cash + sum(usds), 2),
        exit_reasons=dict(sorted(reasons.items())),
        avg_hold_min=round(sum(x["hold_min"] for x in trades) / n, 2),
    )


def eval_tape(name, days, start_cash=379.39, fees=(1.60, 1.80, 0.80),
              rule=None):
    rule = dict(LIVE) if rule is None else dict(rule)
    bars, T = load_tape(name, days)
    gate = btc_gate(bars, T)
    mv = move_matrix(bars, T)
    half = (days // 2) * 1440
    segments = {
        "full": (0, T),
        "half1": (0, half),
        "half2": (half, T),
    }
    out = dict(tape=name, days=days, minutes=T,
               window_start_utc=datetime.fromtimestamp(
                   __import__("calendar").timegm((2026, 1, 1, 0, 0, 0)),
                   timezone.utc).isoformat() if "back" in name else
               "2026-08-13T00:00:00+00:00",
               halves=dict(half1_days=days // 2, half2_days=days - days // 2),
               rule=rule, start_cash_usd=start_cash, fees={})
    for fee in fees:
        fee_out = {}
        for seg, (a, b) in segments.items():
            trades, cash = simulate(
                bars, gate, mv, a, b, fee,
                entry_move_pct=rule["entry_move_pct"],
                goal_pct=rule["goal_pct"], stop_pct=rule["stop_pct"],
                hold_min=rule["hold_min"], trade_pct=rule["trade_pct"],
                min_cash_usd=rule["min_cash_usd"],
                cooldown_min=rule["cooldown_min"], start_cash=start_cash)
            st = stats(trades, fee, rule["goal_pct"], rule["stop_pct"],
                       start_cash)
            st["final_cash"] = round(cash, 2)
            fee_out[seg] = st
        out["fees"][f"{fee:.2f}"] = fee_out
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="bot_cherry_live_rule_result.json")
    ap.add_argument("--start-cash", type=float, default=379.39)
    args = ap.parse_args()
    t0 = time.time()
    back = eval_tape("race_bars_back.npz", DAYS_BACK,
                     start_cash=args.start_cash)
    front = eval_tape("race_bars.npz", DAYS_FRONT,
                      start_cash=args.start_cash)
    doc = dict(
        format="scout_bot_cherry_live_rule_v1",
        created_at=_now(),
        exact_rule=LIVE,
        note=("Back tape strict unseen window 2026-01-01..2026-08-12 "
              "(224 days, split into 112-day halves). Front tape "
              "2026-08-13..2026-12-20 (130 days, split into 65-day halves). "
              "Flat round-trip fee charged on the 35% ticket; no spread "
              "added. Buy blocked when available cash < $50."),
        elapsed_s=None,
        back=back,
        front=front,
    )
    doc["elapsed_s"] = round(time.time() - t0, 2)
    out = ROOT / args.out
    out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    for tape in ("back", "front"):
        print(f"\n== {tape} ({doc[tape]['tape']}) ==")
        for fee, segs in doc[tape]["fees"].items():
            for seg in ("half1", "half2", "full"):
                s = segs[seg]
                print(f"fee {fee}% {seg:5s}: trades={s['trades']} "
                      f"win={s['win_rate_pct']:.2f}% "
                      f"BE={s['breakeven_win_rate_pct']:.2f}% "
                      f"net%={s['mean_net_pct']:+.4f} "
                      f"net$/trade={s['mean_net_usd']:+.4f} "
                      f"total$={s['total_net_usd']:+.2f} "
                      f"final=${s['final_cash']:.2f}")
    print(f"\nwrote {out} in {doc['elapsed_s']}s")


if __name__ == "__main__":
    main()
