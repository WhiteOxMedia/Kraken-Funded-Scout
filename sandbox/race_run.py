"""Run contest grids and print per-tier tables for Round 12."""
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import race_engine as re
import race_signals as rs

OUT = Path(__file__).resolve().parent

# attempt grids
DAYS = 114  # start days Aug 14 .. Dec 5 inclusive (day 1 .. 114)
START_DAY0 = 1  # Aug 14 00:00


def attempts_for(tier):
    out = []
    if tier == "1k":
        for ci in range(len(rs.COINS)):
            for day in range(START_DAY0, START_DAY0 + DAYS):
                out.append((day * 1440, ci))
    else:
        for day in range(START_DAY0, START_DAY0 + DAYS):
            for hh in range(0, 24, 2):
                out.append((day * 1440 + hh * 60, None))
    return out


def run_tier(d, tier, rule, exit_kw, params):
    ent = d.entries(rule)
    out = d.outcomes(rule, **exit_kw)
    res = []
    for start, ci in attempts_for(tier):
        r = re.simulate(tier, ent["tiers"][tier], out, start,
                        params, coin_only=ci)
        r["start"] = start
        r["coin"] = ci
        res.append(r)
    return res


def summarize(tier, res):
    n = len(res)
    p = [r for r in res if r["result"] == "PASS"]
    f = [r for r in res if r["result"] == "FAIL"]
    f_floor = [r for r in f if r["cause"] == "floor"]
    f_rat = [r for r in f if r["cause"] == "ratchet"]
    u = [r for r in res if r["result"] == "UNFIN"]
    days = sorted(r["days"] for r in p)
    return dict(
        tier=tier, attempts=n, pass_n=len(p),
        pass_rate=len(p) / n if n else 0.0,
        fail_floor=len(f_floor), fail_ratchet=len(f_rat),
        unfinished=len(u),
        med_days=round(statistics.median(days), 2) if days else None,
        best_days=round(min(days), 2) if days else None,
        p90_days=round(float(np.percentile(days, 90)), 2) if days else None,
        mean_balance=round(float(np.mean([r["balance"] for r in res])), 2),
        worst_balance=round(float(min(r["worst"] for r in res)), 2),
        med_worst=round(float(np.median([r["worst"] for r in res])), 2),
        mean_trades=round(float(np.mean([r["trades"] for r in res])), 1),
        by_month=by_month(res), by_coin=by_coin(res), raw=res)


def print_summary(tag, rows):
    print(f"\n=== {tag} ===")
    print(f"{'tier':>5}{'N':>6}{'PASS':>6}{'rate':>8}{'flr':>6}{'rat':>6}"
          f"{'unfin':>6}{'medD':>7}{'bestD':>7}{'meanBal':>11}{'worst':>11}{'trades':>8}")
    for r in rows:
        md = "-" if r["med_days"] is None else f"{r['med_days']:.1f}"
        bd = "-" if r["best_days"] is None else f"{r['best_days']:.1f}"
        print(f"{r['tier']:>5}{r['attempts']:>6}{r['pass_n']:>6}"
              f"{100*r['pass_rate']:>7.1f}%{r['fail_floor']:>6}"
              f"{r['fail_ratchet']:>6}{r['unfinished']:>6}{md:>7}{bd:>7}"
              f"{r['mean_balance']:>11,.1f}{r['worst_balance']:>11,.1f}"
              f"{r['mean_trades']:>8.1f}")


def run_config(d, tag, rule, exit_kw, params, save=True, verbose=True):
    t0 = time.time()
    rows = []
    for tn in ("1k", "10k", "25k", "100k"):
        res = run_tier(d, tn, rule, exit_kw, params)
        rows.append(summarize(tn, res))
    if verbose:
        print_summary(tag, rows)
        print(f"  config time {time.time()-t0:.1f}s")
    if save:
        slim = []
        for r in rows:
            rr = {k: v for k, v in r.items() if k != "raw"}
            slim.append(rr)
        rec = dict(tag=tag, rule=rule, exit=exit_kw, params=params,
                   tiers=slim, seconds=round(time.time() - t0, 1))
        p = OUT / "race_runs.jsonl"
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    return rows


def _month(start_bar):
    ts = rs.T0 + start_bar * 60
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m")


def by_month(res):
    out = {}
    for r in res:
        m = _month(r["start"])
        d = out.setdefault(m, dict(n=0, pass_n=0, fail_floor=0,
                                   fail_ratchet=0, unfin=0))
        d["n"] += 1
        if r["result"] == "PASS":
            d["pass_n"] += 1
        elif r["result"] == "FAIL":
            if r["cause"] == "floor":
                d["fail_floor"] += 1
            else:
                d["fail_ratchet"] += 1
        else:
            d["unfin"] += 1
    return out


def by_coin(res):
    out = {}
    for r in res:
        if r.get("coin") is None:
            continue
        c = rs.COINS[r["coin"]]
        d = out.setdefault(c, dict(n=0, pass_n=0, fail_floor=0,
                                   fail_ratchet=0, unfin=0))
        d["n"] += 1
        if r["result"] == "PASS":
            d["pass_n"] += 1
        elif r["result"] == "FAIL":
            if r["cause"] == "floor":
                d["fail_floor"] += 1
            else:
                d["fail_ratchet"] += 1
        else:
            d["unfin"] += 1
    return out


if __name__ == "__main__":
    d = re.Data()
    re.set_bars(d.bars)
    base = dict(risk_share=0.25, ratchet="owner", max_trades_per_day=None,
                hours=None, rotate="oldest", slot_rule="shared")
    # baseline I0: trend pullback, wide 2.5% trail, 3-day hold
    run_config(d, "I1 trend_pullback trail2.5 hold3d ratchet owner",
               "trend_pullback", dict(goal=None, trail=0.025,
                                      hold_min=3 * 1440), base)
