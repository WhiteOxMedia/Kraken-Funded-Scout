"""Shared back-tape metrics for the registered rows, harmony_back and volscale.

Every trade carries a net amount in dollars on the $1,000 stake used by the
sandbox runners.  A $100 account is represented by scaling that net by 0.1:
final_100 = 100 + total_net / 10.  The median final at $100 across start
shifts is the median of those per-shift final values.  A run is above start
when final_100 > 100.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

STAKE = 1000.0


def trade_time(t):
    for key in ("ts0", "entry_ts", "ts"):
        if key in t and t[key] is not None:
            return float(t[key])
    raise KeyError("trade has no time field")


def compact(trades):
    return [dict(pair=t.get("pair"), ts=trade_time(t), net=round(float(t["net"]), 4))
            for t in trades]


def evaluate(trades, t0, t1):
    """Summarize one row on one tape window."""
    if not trades:
        return dict(n=0, mean=None, mean_return_pct=None, med=None, total=0.0,
                    final_100=100.0, median_trade_final_100=None,
                    h1_n=0, h1_mean=None, h2_n=0, h2_mean=None,
                    coins={}, top_coin=None, top_coin_share_pct=None,
                    net_without_top_coin=None, not_one_coin=False,
                    months={}, best_month=None, best_month_share_pct=None,
                    net_without_best_month=None, not_one_month=False,
                    pass_checks=dict(mean_positive=False, n_ge_100=False,
                                     both_halves_positive=False,
                                     not_one_coin=False, not_one_month=False,
                                     passed=False))
    nets = np.asarray([float(t["net"]) for t in trades], dtype=float)
    ts = np.asarray([trade_time(t) for t in trades], dtype=float)
    pairs = [str(t.get("pair")) for t in trades]
    n = int(len(nets))
    total = float(nets.sum())
    mean = total / n
    med = float(np.median(nets))
    mid = (float(t0) + float(t1)) / 2.0
    h1 = nets[ts < mid]
    h2 = nets[ts >= mid]

    coins = {}
    for p in sorted(set(pairs)):
        v = nets[np.asarray([q == p for q in pairs])]
        coins[p] = dict(n=int(len(v)), total=round(float(v.sum()), 2),
                        mean=round(float(v.mean()), 3),
                        share_pct=(round(100.0 * float(v.sum()) / total, 1)
                                   if total > 0 else None))
    top_coin = max(coins, key=lambda p: coins[p]["total"]) if coins else None
    top_total = coins[top_coin]["total"] if top_coin else 0.0
    top_share = (round(100.0 * top_total / total, 1)
                 if top_coin and abs(total) > 1e-9 else None)
    pos_coin_total = sum(max(0.0, v["total"]) for v in coins.values())
    top_gross_share = (round(100.0 * max(0.0, top_total) / pos_coin_total, 1)
                       if top_coin and pos_coin_total > 0 else None)
    net_without_top = round(total - top_total, 2)
    not_one_coin = bool(total > 0 and net_without_top > 0)

    months = {}
    for m in sorted(set(datetime.fromtimestamp(float(t), timezone.utc).strftime("%Y-%m")
                        for t in ts)):
        v = nets[np.asarray([
            datetime.fromtimestamp(float(t), timezone.utc).strftime("%Y-%m") == m
            for t in ts], dtype=bool)]
        months[m] = dict(n=int(len(v)), total=round(float(v.sum()), 2),
                         mean=round(float(v.mean()), 3))
    best_month = max(months, key=lambda m: months[m]["total"]) if months else None
    best_total = months[best_month]["total"] if best_month else 0.0
    best_share = round(100.0 * best_total / total, 1) if total > 0 and best_month else None
    net_without_best = round(total - best_total, 2)
    pos_months = sum(1 for m in months.values() if m["mean"] > 0)
    not_one_month = bool(total > 0 and net_without_best > 0 and pos_months >= 2)

    checks = dict(
        mean_positive=bool(mean > 0),
        n_ge_100=bool(n >= 100),
        both_halves_positive=bool(len(h1) and len(h2) and h1.mean() > 0 and h2.mean() > 0),
        not_one_coin=not_one_coin,
        not_one_month=not_one_month,
    )
    checks["passed"] = all(checks.values())

    return dict(
        n=n,
        mean=round(mean, 3),
        mean_return_pct=round(mean / STAKE * 100.0, 3),
        med=round(med, 2),
        total=round(total, 2),
        final_100=round(100.0 + total / 10.0, 2),
        median_trade_final_100=round(100.0 + med / 10.0, 2),
        win=round(100.0 * float((nets > 0).mean()), 1),
        h1_n=int(len(h1)),
        h1_mean=round(float(h1.mean()), 2) if len(h1) else None,
        h2_n=int(len(h2)),
        h2_mean=round(float(h2.mean()), 2) if len(h2) else None,
        worst=round(float(nets.min()), 2),
        best=round(float(nets.max()), 2),
        coins=coins,
        top_coin=top_coin,
        top_coin_share_pct=top_share,
        top_coin_gross_share_pct=top_gross_share,
        net_without_top_coin=net_without_top,
        not_one_coin=not_one_coin,
        months=months,
        best_month=best_month,
        best_month_share_pct=best_share,
        net_without_best_month=net_without_best,
        not_one_month=not_one_month,
        pass_checks=checks,
    )
