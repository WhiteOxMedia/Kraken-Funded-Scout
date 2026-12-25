"""Liquidity gates re-priced per window, and one continuous running total.

The trade stream is the book's own realized round trips (contest_trades.jsonl).
Each rule only decides which of those round trips is allowed; pnl is the one the
book actually booked. This is the only trade-level record that spans all four
months, so it is the honest test bed. Its limit: a different coin set would have
produced slightly different entries, so results are a filter test, not a fresh
simulation.

Gate rule: a coin may trade in window W when the 10th percentile of its hourly
turnover over the 14 days BEFORE W clears the slot. The window itself is never
used to price its own gate.

Outputs sandbox/calibration.json and prints every table.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SB = Path(__file__).resolve().parent / "sandbox.db"
OUT = Path(__file__).resolve().parent
TRADES = Path.home() / "Workspace" / "kraken_scout" / "contest_trades.jsonl"
LOOKBACK_DAYS = 14
KEYS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD", "ADAUSD",
        "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]


def p10(vals):
    vals = sorted(vals)
    return vals[max(0, int(round(0.10 * (len(vals) - 1))))]


def load_trades():
    out = []
    for line in TRADES.open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not r.get("sold_at") or r.get("pnl_net") is None:
            continue
        sold = datetime.fromisoformat(r["sold_at"]).astimezone(timezone.utc)
        try:
            held = float(r.get("held_min") or 0)
        except ValueError:
            held = 0.0
        entry = sold - timedelta(minutes=held)
        pnl = float(r["pnl_net"])
        # the book's own equity before the trade, so each trade becomes a return
        try:
            before = float(r["balance_after"]) - pnl
        except (TypeError, ValueError, KeyError):
            before = 0.0
        if before <= 0:
            continue
        ret = max(-0.9, min(2.0, pnl / before))
        out.append({
            "pair": str(r["pair"]).replace("/", ""),
            "entry": entry, "exit": sold,
            "pnl": pnl, "ret": ret,
            "held_min": held,
            "size": float(r.get("size") or 0) or None,
            "cost_rt": float(r.get("cost_rt") or 0),
            "entry_px": float(r.get("entry") or 0) or None,
        })
    out.sort(key=lambda t: t["exit"])
    return out


def load_windows():
    doc = json.loads((OUT / "windows.json").read_text())
    for w in doc["windows"]:
        w["start_dt"] = datetime.strptime(w["start"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        w["end_dt"] = datetime.strptime(w["end"], "%Y-%m-%d").replace(tzinfo=timezone.utc) \
            + timedelta(days=1)
        w["tune_dt"] = datetime.strptime(w["tune"][1], "%Y-%m-%d %H:%M").replace(
            tzinfo=timezone.utc) + timedelta(minutes=1)
    return doc["windows"]


def gate_for(con, windows):
    """Per window per coin: thin hour from the days before the window, or None."""
    gates = {}
    for w in windows:
        lo = w["start_dt"] - timedelta(days=LOOKBACK_DAYS)
        rows = con.execute(
            "SELECT pair, turnover_usd FROM depth_hourly WHERE hour_ts>=? AND hour_ts<?",
            (int(lo.timestamp()), int(w["start_dt"].timestamp()))).fetchall()
        per = {}
        for pair, turn in rows:
            per.setdefault(pair, []).append(turn)
        hours_available = max((len(v) for v in per.values()), default=0)
        gates[w["id"]] = {"hours_available": hours_available,
                          "coins": {p: (p10(v) if len(v) >= 24 else None)
                                    for p, v in per.items()}}
    return gates


def run(variant, trades, windows, gates, prior_winners):
    """One continuous run from $1,000. Returns window rows and totals."""
    balance = 1000.0
    peak = balance
    max_dd = 0.0
    streak = longest = 0
    n = 0
    per_window = []
    trade_log = []
    for w in windows:
        allowance = variant_allows(variant, w, gates, prior_winners, trades)
        start_bal = balance
        wn = 0
        for t in trades:
            if not (w["start_dt"] <= t["exit"] < w["end_dt"]):
                continue
            if t["pair"] not in allowance:
                continue
            balance *= (1 + t["ret"])
            n += 1
            wn += 1
            peak = max(peak, balance)
            max_dd = max(max_dd, peak - balance)
            if t["pnl"] < 0:
                streak += 1
                longest = max(longest, streak)
            else:
                streak = 0
            trade_log.append({"window": w["id"], "pair": t["pair"],
                              "exit": t["exit"].isoformat(), "pnl": t["pnl"],
                              "balance": round(balance, 2),
                              "half": "tune" if t["exit"] < w["tune_dt"] else "unseen"})
        per_window.append({"window": w["id"], "start": round(start_bal, 2),
                           "end": round(balance, 2),
                           "pnl": round(balance - start_bal, 2),
                           "trades": wn})
    return {"windows": per_window, "balance": round(balance, 2),
            "net": round(balance - 1000.0, 2), "max_dd": round(max_dd, 2),
            "max_dd_pct": round(100 * max_dd / peak, 2) if peak else 0,
            "longest_loss_run": longest, "trades": n, "log": trade_log}


def variant_allows(variant, w, gates, prior_winners, trades):
    """Which coins may trade in this window under this variant."""
    wid = w["id"]
    g = gates[wid]
    if variant == "all":
        return {t["pair"] for t in trades}
    if variant == "fixed13":
        return set(KEYS)
    if variant.startswith("keys"):
        # the 13 coins, then narrowed by a slot gate and/or last window's winners
        ok = set(KEYS)
        if "gate" in variant:
            slot = int(variant.split("gate")[1].split("_")[0])
            ok &= {p for p, v in g["coins"].items() if v is not None and v >= slot}
        if variant.endswith("winners"):
            ok &= prior_winners(wid)
        return ok
    if variant.startswith("gate"):
        slot = int(variant.split("_")[0].replace("gate", ""))
        ok = {p for p, v in g["coins"].items() if v is not None and v >= slot}
        if variant.endswith("winners"):
            ok &= prior_winners(wid)
        return ok
    if variant == "winners":
        coins = prior_winners(wid)
        return coins if coins else {t["pair"] for t in trades}
    return set()


def main() -> None:
    con = sqlite3.connect(SB)
    windows = load_windows()
    gates = gate_for(con, windows)
    con.close()
    trades = load_trades()

    # prior-window winners: coins with positive net pnl in the window before
    win_pnl = {}
    for w in windows:
        per = {}
        for t in trades:
            if w["start_dt"] <= t["exit"] < w["end_dt"]:
                per[t["pair"]] = per.get(t["pair"], 0.0) + t["pnl"]
        win_pnl[w["id"]] = per

    def prior_winners(wid):
        ids = [w["id"] for w in windows]
        i = ids.index(wid)
        if i == 0:
            return set()
        prev = win_pnl[ids[i - 1]]
        return {p for p, v in prev.items() if v > 0}

    variants = ["all", "fixed13", "gate1000", "gate2500", "gate5000",
                "gate1000_winners", "winners",
                "keys_gate2500", "keys_gate5000", "keys_winners",
                "keys_gate2500_winners"]

    print("gate priced from the days before each window (thin hour, $)")
    for w in windows:
        g = gates[w["id"]]
        passing = sorted((p for p, v in g["coins"].items() if v is not None and v >= 1000),
                         key=lambda p: -g["coins"][p])
        keypass = [p for p in KEYS if p in passing]
        print(f"  {w['id']} {w['start']}: history {g['hours_available']:>3}h, "
              f"{len(passing):>2} coins clear $1,000 "
              f"({len(keypass)}/13 of ours: {', '.join(p[:-3] for p in keypass) or 'none'})")

    results = {}
    for v in variants:
        results[v] = run(v, trades, windows, gates, prior_winners)

    print("\nrunning totals from $1,000, balance carried window to window")
    hdr = f"{'variant':<18}" + "".join(f"{w['id']:>9}" for w in windows) + \
          f"{'end':>9}{'trades':>7}{'maxDD':>8}{'lossRun':>8}"
    print(hdr)
    for v, r in results.items():
        line = f"{v:<18}"
        for pw in r["windows"]:
            line += f"{pw['pnl']:>+9,.0f}"
        line += f"{r['balance']:>9,.0f}{r['trades']:>7}{r['max_dd']:>8,.0f}" \
                f"{r['longest_loss_run']:>8}"
        print(line)

    print("\nwindows that end above their start")
    for v, r in results.items():
        wins = sum(1 for pw in r["windows"] if pw["pnl"] > 0)
        print(f"  {v:<22} {wins}/{len(windows)} windows, net {r['net']:+,.0f}, "
              f"trades {r['trades']}")

    print("\nbest rule in each window (by end balance)")
    for i, w in enumerate(windows):
        order = sorted(results.items(), key=lambda kv: -kv[1]["windows"][i]["end"])
        top = order[0]
        print(f"  {w['id']} {w['start']}: {top[0]:<22} "
              f"{top[1]['windows'][i]['pnl']:+,.0f} net, "
              f"{top[1]['windows'][i]['trades']} trades")

    # per coin and half: how each coin paid (baseline, all trades)
    coin = {}
    for t in trades:
        for w in windows:
            if w["start_dt"] <= t["exit"] < w["end_dt"]:
                half = "tune" if t["exit"] < w["tune_dt"] else "unseen"
                key = t["pair"]
                c = coin.setdefault(key, {"trades": 0, "pnl": 0.0, "unseen_pnl": 0.0,
                                          "unseen_n": 0, "windows": {}})
                c["trades"] += 1
                c["pnl"] += t["pnl"]
                if half == "unseen":
                    c["unseen_pnl"] += t["pnl"]
                    c["unseen_n"] += 1
                c["windows"][w["id"]] = round(c["windows"].get(w["id"], 0.0) + t["pnl"], 2)
                break

    (OUT / "calibration.json").write_text(json.dumps({
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gate_rule": f"thin hour over the {LOOKBACK_DAYS} days before the window",
        "gates": {k: {"hours_available": v["hours_available"], "coins": v["coins"]}
                  for k, v in gates.items()},
        "window_pnl_by_coin": win_pnl,
        "variants": {k: {kk: vv for kk, vv in v.items() if kk != "log"}
                     for k, v in results.items()},
        "coin": coin,
        "trades_by_window": {w["id"]: sum(1 for t in trades
                                          if w["start_dt"] <= t["exit"] < w["end_dt"])
                             for w in windows},
    }, indent=1))

    print("\ncoins on the unseen halves (baseline, all trades)")
    ranked = sorted(coin.items(), key=lambda kv: kv[1]["unseen_pnl"])
    for pair, c in ranked[:3]:
        print(f"  worst {pair:<11} unseen {c['unseen_pnl']:>+8,.0f} over {c['unseen_n']:>1} trades")
    for pair, c in ranked[-3:][::-1]:
        print(f"  best  {pair:<11} unseen {c['unseen_pnl']:>+8,.0f} over {c['unseen_n']:>1} trades")


if __name__ == "__main__":
    main()
