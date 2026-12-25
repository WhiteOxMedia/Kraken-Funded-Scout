"""Honest simulator for the live bot's cherry-picker rule.

Rule copied from kraken_xrp_trading_bot/cherry_picker.py + gearbox/small_balance:
  * 13 coins, 1m closes.
  * BTC gate: completed 15m close > rising 20-period EMA.
  * move = close[t] / close[t-24] - 1 >= 2.50%.
  * strongest move wins; one position at a time; all cash (99% spend), $50 min ticket.
  * exit: stop -1.25%, goal +1.50%, time stop 180 min; stop checked before goal.
  * 90-minute duplicate-buy cooldown on the same coin.

Cost model:
  * fee_side: Kraken fee per side (actual recent ledger = 0.80% per side).
  * spread cost per coin from Scout spread_table.json avg_pct / 100, charged once on exit.
"""
from __future__ import annotations

import json
import math
import statistics
from bisect import bisect_left
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
SCOUT_SPREAD = Path(r"C:\Users\owner\Workspace\kraken_scout\spread_table.json")
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
BASE = {c: c.replace("USD", "") for c in COINS}
MIN_TICKET = 50.0
TRADE_PCT = 0.99
STOP = 0.0125
GOAL = 0.0150
HOLD = 180
COOLDOWN = 90
# Kraken minimum order amounts (read-only ccxt fetch 2026-12-15).
MIN_ORDER = {"ADA": 20.0, "AVAX": 0.5, "BTC": 0.00006, "ETH": 0.002,
             "HYPE": 0.06, "NEAR": 1.0, "SOL": 0.05, "SUI": 5.0,
             "TAO": 0.025, "TRX": 16.0, "UNI": 0.7, "XRP": 4.0, "ZEC": 0.004}


def load_spread():
    d = json.loads(SCOUT_SPREAD.read_text(encoding="utf-8")).get("pairs", {})
    out = {}
    for c in COINS:
        k = BASE[c]
        ent = d.get(k) or d.get(k + "USD") or {}
        # avg_pct is a percent; /100 gives round-trip fraction.
        out[c] = max(1e-5, float(ent.get("avg_pct", 0.08)) / 100.0)
    return out


class Tape:
    def __init__(self, path):
        self.path = Path(path)
        z = np.load(self.path)
        self.T = len(z["BTCUSD_C"])
        self.C = {c: z[f"{c}_C"].astype(np.float64) for c in COINS}
        self.O = {c: z[f"{c}_O"].astype(np.float64) for c in COINS}
        self.H = {c: z[f"{c}_H"].astype(np.float64) for c in COINS}
        self.L = {c: z[f"{c}_L"].astype(np.float64) for c in COINS}
        self.V = {c: z[f"{c}_V"].astype(np.float64) for c in COINS}
        self.OK = {c: z[f"{c}_OK"].astype(bool) for c in COINS}
        self.spread = load_spread()
        self._gate_cache = {}
        self._move = None

    def gate(self, mode="completed"):
        """Minute-level BTC gate from 15m closes."""
        key = mode
        if key in self._gate_cache:
            return self._gate_cache[key]
        btc_c = self.C["BTCUSD"]
        nb = self.T // 15
        bclose = btc_c[15 - 1::15][:nb].astype(np.float64)
        ema = np.full(nb, np.nan)
        k = 2.0 / 21.0
        if nb >= 20:
            ema[19] = bclose[:20].mean()
            for i in range(20, nb):
                ema[i] = (bclose[i] - ema[i - 1]) * k + ema[i - 1]
        gate_b = np.zeros(nb, dtype=bool)
        gate_b[20:] = (bclose[20:] > ema[20:]) & (ema[20:] > ema[19:-1])
        T = self.T
        if mode == "completed":
            # minute t uses last completed 15m bucket: (t+1)//15 - 1
            last_b = (np.arange(T) + 1) // 15 - 1
        elif mode == "in_progress":
            # fallback path uses current in-progress 15m bar as last close
            last_b = np.arange(T) // 15
        else:
            raise ValueError(mode)
        g = np.zeros(T, dtype=bool)
        ok = last_b >= 20
        g[ok] = gate_b[last_b[ok]]
        self._gate_cache[key] = g
        return g

    def moves(self):
        if self._move is None:
            T = self.T
            mv = np.full((len(COINS), T), np.nan, dtype=np.float64)
            for i, c in enumerate(COINS):
                C = self.C[c]
                mv[i, 24:] = C[24:] / C[:-24] - 1.0
            self._move = mv
        return self._move


def build_events(tape: Tape, threshold=0.025, gate_mode="completed",
                 require_ok=False, rank="move", extra_filter=None,
                 cooldown_ok=True):
    """Return list of event dicts for the best candidate at each minute."""
    T = tape.T
    gate = tape.gate(gate_mode)
    mv = tape.moves()
    mask = (mv >= threshold) & gate[None, :]
    if require_ok:
        for i, c in enumerate(COINS):
            ok = tape.OK[c]
            ok24 = np.r_[np.zeros(24, dtype=bool), ok[:-24]]
            mask[i] &= ok & ok24
    if extra_filter is not None:
        mask &= extra_filter(tape, mv, threshold)
    # rank score: default move; could be custom matrix/function
    if rank == "move" or not callable(rank):
        score = mv
    else:
        score = rank(tape, mv, threshold)
    score = np.where(mask, score, -np.inf)
    best = np.argmax(score, axis=0)
    has = np.isfinite(score[best, np.arange(T)])
    # tie rule: argmax picks first index = ACTIVE order; good.
    ts = np.flatnonzero(has)
    events = []
    for t in ts:
        i = int(best[t])
        c = COINS[i]
        m = float(mv[i, t])
        # number of candidates at this minute
        n_cand = int(mask[:, t].sum())
        events.append(dict(t=int(t), coin=c, move=m, n_cand=n_cand,
                           rank_move=m))
    return events


def outcome(tape: Tape, coin: str, t: int, stop=STOP, goal=GOAL, hold=HOLD,
            mode="close", entry_price=None):
    """Exit outcome for entering coin at minute t close (or given price)."""
    C = tape.C[coin]
    O, H, L = tape.O[coin], tape.H[coin], tape.L[coin]
    T = tape.T
    px = float(C[t] if entry_price is None else entry_price)
    if px <= 0 or t + 1 >= T:
        return None
    t1 = min(t + int(hold) + 1, T)
    end = t1 - 1
    # last checked minute = t+hold (if available)
    if mode == "close":
        for j in range(t + 1, t1):
            pnl = C[j] / px - 1.0
            if pnl <= -stop:
                return dict(exit_t=j, exit_px=float(C[j]), gross=pnl,
                            reason="stop", hold=j - t)
            if pnl >= goal:
                return dict(exit_t=j, exit_px=float(C[j]), gross=pnl,
                            reason="goal", hold=j - t)
        j = end
        return dict(exit_t=j, exit_px=float(C[j]), gross=float(C[j] / px - 1.0),
                    reason="time", hold=j - t)
    # intrabar high/low: stop first, gap fill at open if gapped
    stop_px = px * (1.0 - stop)
    goal_px = px * (1.0 + goal)
    for j in range(t + 1, t1):
        if L[j] <= stop_px:
            fill = min(float(O[j]), stop_px)
            return dict(exit_t=j, exit_px=fill, gross=fill / px - 1.0,
                        reason="stop", hold=j - t)
        if H[j] >= goal_px:
            fill = max(float(O[j]), goal_px)
            return dict(exit_t=j, exit_px=fill, gross=fill / px - 1.0,
                        reason="goal", hold=j - t)
    j = end
    return dict(exit_t=j, exit_px=float(C[j]), gross=float(C[j] / px - 1.0),
                reason="time", hold=j - t)


def net_factor(gross, cost, fee_side):
    """Cash multiplier on the amount spent (not on whole balance).

    Buy: spend S, fee_side*S. Sell: S*(1+gross), spread cost applied once
    on exit, sell fee_side on proceeds.
    """
    return (1.0 + gross) * (1.0 - cost) * (1.0 - fee_side) - (1.0 + fee_side)


def simulate_run(tape: Tape, events, start_t: int, end_t: int,
                 start_bal=100.0, fee_side=0.008, cost_mult=1.0,
                 stop=STOP, goal=GOAL, hold=HOLD, exit_mode="close",
                 ticket_mode="all_cash", fixed_ticket=50.0,
                 threshold=0.025, event_filter=None, outcome_cache=None,
                 event_times=None):
    """One forward run from start_t to end_t. Returns final cash and trades."""
    cash = float(start_bal)
    trades = []
    last_buy = {}
    if event_times is None:
        event_times = [e["t"] for e in events]
    idx = bisect_left(event_times, start_t)
    next_free = start_t
    if outcome_cache is None:
        outcome_cache = {}
    while idx < len(events):
        e = events[idx]
        t = e["t"]
        if t >= end_t:
            break
        if t < next_free:
            idx += 1
            continue
        cash = cash  # flat
        if cash < MIN_TICKET:
            break
        coin = e["coin"]
        if event_filter is not None and not event_filter(e, tape, cash):
            idx += 1
            continue
        if coin in last_buy and t - last_buy[coin] < COOLDOWN:
            idx += 1
            continue
        px = float(tape.C[coin][t])
        spend = cash * TRADE_PCT if ticket_mode == "all_cash" else min(cash * TRADE_PCT, fixed_ticket)
        if spend < MIN_TICKET or spend <= 0:
            break
        # Kraken minimum order volume
        if spend / px < MIN_ORDER.get(BASE[coin], 0.0):
            idx += 1
            continue
        key = (coin, t, stop, goal, hold, exit_mode)
        out = outcome_cache.get(key)
        if out is None:
            out = outcome(tape, coin, t, stop, goal, hold, exit_mode)
            outcome_cache[key] = out
        if out is None:
            idx += 1
            continue
        # If exit is beyond end_t, mark to market at end_t-1 close (if still open)
        if out["exit_t"] >= end_t:
            mark_px = float(tape.C[coin][end_t - 1])
            gross = mark_px / px - 1.0
            exit_t = end_t - 1
            reason = "open_at_end"
        else:
            gross = out["gross"]
            exit_t = out["exit_t"]
            reason = out["reason"]
        cost = tape.spread[coin] * cost_mult
        nf = net_factor(gross, cost, fee_side)
        new_cash = cash - spend * (1.0 + fee_side) + spend * (1.0 + gross) * (1.0 - cost) * (1.0 - fee_side)
        trades.append(dict(coin=coin, entry_t=t, exit_t=exit_t, hold=exit_t - t,
                           move=e["move"], gross=gross, reason=reason,
                           net_pnl=new_cash - cash, cash_after=new_cash,
                           spread=cost, n_cand=e["n_cand"]))
        cash = new_cash
        last_buy[coin] = t
        next_free = exit_t + 1
        idx = bisect_left(event_times, next_free, idx)
    return dict(final=cash, trades=trades, start_bal=start_bal,
                ret_pct=(cash / start_bal - 1.0) * 100.0)


def run_starts(tape: Tape, events, start_days, horizon_days, start_bal=100.0,
               end_cap_days=None, **kwargs):
    """Run one forward test from each start day; horizon in days (or to cap)."""
    T = tape.T
    cap = (int(end_cap_days) * 1440) if end_cap_days else T
    finals = []
    all_trades = []
    event_times = [e["t"] for e in events]
    outcome_cache = kwargs.pop("outcome_cache", {})
    for d in start_days:
        s = int(d) * 1440
        e = min(s + int(horizon_days * 1440), cap)
        if e <= s:
            continue
        res = simulate_run(tape, events, s, e, start_bal=start_bal,
                           event_times=event_times, outcome_cache=outcome_cache,
                           **kwargs)
        finals.append(res["final"])
        all_trades.extend(res["trades"])
    return dict(finals=finals, trades=all_trades,
                median=statistics.median(finals) if finals else None,
                mean=statistics.mean(finals) if finals else None,
                min=min(finals) if finals else None,
                max=max(finals) if finals else None,
                pct_positive=sum(1 for x in finals if x > start_bal) / len(finals) if finals else None)


if __name__ == "__main__":
    tape = Tape(ROOT / "race_bars_back.npz")
    events = build_events(tape, 0.025, "completed")
    print("events", len(events), flush=True)
    for horizon in (30, 60, None):
        for fee_side in (0.0004, 0.008):
            for mode in ("close", "hl"):
                kw = dict(fee_side=fee_side, exit_mode=mode)
                if horizon is None:
                    # 224 starts, each runs to end of unseen window (224 days)
                    r = run_starts(tape, events, range(224), horizon_days=224,
                                   start_bal=100.0, end_cap_days=224, **kw)
                else:
                    r = run_starts(tape, events, range(224), horizon_days=horizon,
                                   start_bal=100.0, end_cap_days=263, **kw)
                tr = r["trades"]
                wins = sum(1 for x in tr if x["net_pnl"] > 0)
                print(f"h={horizon} fee_side={fee_side} mode={mode} "
                      f"med100={r['median']:.2f} mean={r['mean']:.2f} "
                      f"min={r['min']:.2f} max={r['max']:.2f} trades={len(tr)} "
                      f"win%={100*wins/max(1,len(tr)):.1f}", flush=True)
