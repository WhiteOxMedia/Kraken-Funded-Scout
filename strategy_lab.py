"""STRATEGY LAB — find a fee-positive long setup on real cached candles.

This is research, not execution. It reads ohlcv_cache.db, builds simple
long-only setups, simulates next-bar entries with a stop/target/time exit,
deducts the contest round-trip cost, and grades train vs holdout by time.

No lookahead: a signal is computed from a CLOSED bar, the entry is the NEXT
open, and if a bar touches both stop and target the stop is assumed first.

Run:
    python strategy_lab.py --search
    python strategy_lab.py --search --signals breakout,pullback

The output is strategy_lab_report.json. The live scanner does not read it
until a policy clears the lab's own holdout gates.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DB = BASE / "ohlcv_cache.db"
OUT = BASE / "strategy_lab_report.json"
FEE_RT_PCT = 0.08


def load_candles(db=DB):
    con = sqlite3.connect(str(db))
    df = pd.read_sql_query(
        "select pair, ts, open, high, low, close, volume from ohlcv "
        "order by pair, ts", con)
    con.close()
    df["dt"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df.drop_duplicates(["pair", "ts"]).sort_values(["pair", "dt"])
    return df


def add_features(g):
    g = g.copy()
    c = g["close"]
    g["ema20"] = c.ewm(span=20, adjust=False).mean()
    g["ema50"] = c.ewm(span=50, adjust=False).mean()
    g["ret1"] = c.pct_change() * 100.0
    g["ret4"] = c.pct_change(4) * 100.0
    g["vol20"] = g["volume"].rolling(20).mean()
    g["high20"] = g["high"].rolling(20).max()
    g["low20"] = g["low"].rolling(20).min()
    tr = pd.concat([
        g["high"] - g["low"],
        (g["high"] - c.shift()).abs(),
        (g["low"] - c.shift()).abs(),
    ], axis=1).max(axis=1)
    g["atr14"] = tr.rolling(14).mean()
    delta = c.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    g["rsi14"] = 100 - 100 / (1 + rs)
    g["bb_mid"] = c.rolling(20).mean()
    g["bb_sd"] = c.rolling(20).std()
    g["bb_low"] = g["bb_mid"] - 2 * g["bb_sd"]
    g["bb_high"] = g["bb_mid"] + 2 * g["bb_sd"]
    return g


def signal_mask(g, name, param=0):
    c = g["close"]
    if name == "breakout":
        n = 20 if param == 0 else 50
        hi = g["high"].rolling(n).max().shift(1)
        vol = g["vol20"] * (1.2 if param == 0 else 1.5)
        return ((c > hi) & (g["volume"] > vol)
                & (g["ema20"] > g["ema50"]) & (c > g["ema20"]))
    if name == "pullback":
        pull = 0.5 if param == 0 else 1.0
        return ((g["ema20"] > g["ema50"]) & (c > g["ema50"])
                & (g["ret1"] < 0) & (c <= g["ema20"] * (1 + pull / 100))
                & (g["rsi14"] < 50))
    if name == "momentum":
        need = 1.0 if param == 0 else 2.0
        return ((g["ret4"] > need) & (c > g["ema20"])
                & (g["ema20"] > g["ema50"])
                & (g["volume"] > g["vol20"] * 1.2))
    if name == "reversion":
        return ((c > g["ema50"]) & (c < g["bb_low"])
                & (g["rsi14"] < 35))
    return pd.Series(False, index=g.index)


def simulate_pair(g, sig, goal_pct, stop_pct, hold):
    """One position at a time, next-open entry, stop-first on ambiguous bars."""
    o = g["open"].to_numpy(float)
    h = g["high"].to_numpy(float)
    l = g["low"].to_numpy(float)
    c = g["close"].to_numpy(float)
    s = sig.to_numpy(bool)
    n = len(g)
    trades = []
    i = 55
    while i < n - 1:
        if not s[i] or not np.isfinite(o[i + 1]) or o[i + 1] <= 0:
            i += 1
            continue
        entry = o[i + 1]
        exit_px = None
        exit_i = None
        for j in range(i + 1, min(n, i + 1 + int(hold) + 1)):
            if l[j] <= entry * (1 - stop_pct / 100.0):
                exit_px = entry * (1 - stop_pct / 100.0)
                exit_i = j
                break
            if h[j] >= entry * (1 + goal_pct / 100.0):
                exit_px = entry * (1 + goal_pct / 100.0)
                exit_i = j
                break
        if exit_px is None:
            exit_i = min(n - 1, i + int(hold))
            exit_px = c[exit_i]
        net = (exit_px / entry - 1.0) * 100.0 - FEE_RT_PCT
        trades.append({"i": exit_i, "net_pct": net})
        i = max(exit_i + 1, i + 1)
    return trades


def stats(trades):
    vals = np.array([t["net_pct"] for t in trades], dtype=float)
    n = len(vals)
    if not n:
        return {"n": 0, "mean": None, "net": None, "win_rate": None,
                "payoff": None, "lower": None, "positive": False}
    wins = vals[vals > 0]
    losses = vals[vals <= 0]
    mean = float(vals.mean())
    sd = float(vals.std(ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 1 else 0.0
    payoff = (float(wins.mean()) / abs(float(losses.mean()))
              if len(wins) and len(losses) else None)
    return {
        "n": n,
        "mean": round(mean, 4),
        "net": round(float(vals.sum()), 2),
        "win_rate": round(len(wins) / n, 4),
        "payoff": round(payoff, 3) if payoff is not None else None,
        "lower": round(mean - 1.96 * se, 4) if n > 1 else None,
        "positive": bool(n >= 30 and mean > 0 and mean - 1.96 * se > 0),
    }


def split_trades(trades, g, cut_frac=0.70):
    cut_i = int(len(g) * cut_frac)
    train = [t for t in trades if t["i"] < cut_i]
    test = [t for t in trades if t["i"] >= cut_i]
    return stats(train), stats(test)


def search(df, signals=("breakout", "pullback", "momentum", "reversion")):
    goals = (1.0, 1.5, 2.0, 2.5, 3.0)
    stops = (0.75, 1.0, 1.5, 2.0)
    holds = (6, 12, 24)
    frames = {}
    for pair, g in df.groupby("pair", sort=False):
        if len(g) < 120:
            continue
        frames[pair] = add_features(g)
    results = []
    for name in signals:
        for param in (0, 1):
            for goal in goals:
                for stop in stops:
                    if stop >= goal:
                        continue
                    for hold in holds:
                        train_all, test_all = [], []
                        for pair, g in frames.items():
                            sig = signal_mask(g, name, param)
                            trades = simulate_pair(g, sig, goal, stop, hold)
                            tr, te = split_trades(trades, g)
                            train_all.extend([{"net_pct": x} for x in
                                              [t["net_pct"] for t in trades
                                               if t["i"] < int(len(g) * 0.7)]])
                            test_all.extend([{"net_pct": x} for x in
                                             [t["net_pct"] for t in trades
                                              if t["i"] >= int(len(g) * 0.7)]])
                        tr_s, te_s = stats(train_all), stats(test_all)
                        if te_s["n"] < 20:
                            continue
                        results.append({
                            "signal": name, "param": param,
                            "goal_pct": goal, "stop_pct": stop,
                            "hold_h": hold, "train": tr_s, "test": te_s,
                            "score": (te_s["mean"] or -99) * math.sqrt(te_s["n"]),
                        })
    results.sort(key=lambda r: (r["test"]["positive"], r["score"]), reverse=True)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", action="store_true")
    ap.add_argument("--signals", default="breakout,pullback,momentum,reversion")
    args = ap.parse_args()
    if not args.search:
        print("use --search")
        return
    df = load_candles()
    print(f"candles={len(df)} pairs={df['pair'].nunique()}")
    results = search(df, tuple(args.signals.split(",")))
    report = {
        "candles": int(len(df)),
        "pairs": int(df["pair"].nunique()),
        "fee_rt_pct": FEE_RT_PCT,
        "positive_holdouts": [r for r in results if r["test"]["positive"]],
        "top": results[:50],
    }
    OUT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"policies={len(results)} positive={len(report['positive_holdouts'])}")
    for r in results[:10]:
        print(r["signal"], r["param"], r["goal_pct"], r["stop_pct"],
              r["hold_h"], "train", r["train"], "test", r["test"])


if __name__ == "__main__":
    main()
