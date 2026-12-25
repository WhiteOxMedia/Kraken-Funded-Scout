"""Coin history: how long each coin traded, how deep it was, how often the book
took it, what a round trip cost, and how it paid in each window.

Reads depth_hourly, depth_summary.json, calibration.json and the signal database
(read-only). Writes sandbox/coin_history.json and prints the table.
"""
from __future__ import annotations

import json
import sqlite3
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

SB = Path(__file__).resolve().parent / "sandbox.db"
OUT = Path(__file__).resolve().parent
SIGNALS = Path.home() / "Workspace" / "kraken_scout" / "signals.db"
KEYS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD", "ADAUSD",
        "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]
MONTHS = ["2026-09", "2026-10", "2026-11", "2026-12"]
START = datetime(2026, 9, 21, tzinfo=timezone.utc)
END = datetime(2026, 12, 14, tzinfo=timezone.utc)


def main() -> None:
    depth = json.loads((OUT / "depth_summary.json").read_text())
    cal = json.loads((OUT / "calibration.json").read_text())
    con = sqlite3.connect(SB)
    rows = con.execute("SELECT pair, hour_ts, turnover_usd FROM depth_hourly").fetchall()
    con.close()

    by_pair: dict[str, list[tuple[int, float]]] = {}
    for pair, hour, turn in rows:
        by_pair.setdefault(pair, []).append((hour, turn))

    # round trip cost and setups per day, from the book's own trades
    trades = []
    for line in (Path.home() / "Workspace" / "kraken_scout" / "contest_trades.jsonl").open(
            encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not r.get("sold_at"):
            continue
        pair = str(r["pair"]).replace("/", "")
        try:
            notional = float(r["size"]) * float(r["entry"])
        except (TypeError, ValueError, KeyError):
            notional = 0.0
        cost_pct = (100.0 * float(r.get("cost_rt") or 0) / notional) if notional else None
        day = datetime.fromisoformat(r["sold_at"]).astimezone(timezone.utc).strftime("%Y-%m-%d")
        trades.append({"pair": pair, "day": day, "cost_pct": cost_pct,
                       "pnl": float(r["pnl_net"]), "sold_at": r["sold_at"]})

    sig = sqlite3.connect(f"file:{SIGNALS.as_posix()}?mode=ro", uri=True, timeout=10)
    sig_rows = sig.execute("SELECT pair, timestamp FROM signals").fetchall()
    sig.close()
    sig_days: dict[str, set] = {}
    for pair, ts in sig_rows:
        sig_days.setdefault(str(pair).replace("/", ""), set()).add(str(ts)[:10])

    total_days = (END - START).days
    out = {}
    for pair in by_pair:
        series = sorted(by_pair[pair])
        days = sorted({datetime.fromtimestamp(h, timezone.utc).strftime("%Y-%m-%d")
                       for h, _ in series})
        mine = [t for t in trades if t["pair"] == pair]
        trade_days = {t["day"] for t in mine}
        costs = [t["cost_pct"] for t in mine if t["cost_pct"] is not None]
        rec = depth.get(pair, {})
        med = [rec.get(m, {}).get("median") for m in MONTHS]
        thin = [rec.get(m, {}).get("p10") for m in MONTHS]
        rec_out = {
            "days_with_volume": len(days),
            "span_days": total_days,
            "first_day": days[0], "last_day": days[-1],
            "median_by_month": med, "thin_by_month": thin,
            "round_trip_pct": round(statistics.median(costs), 4) if costs else None,
            "trades": len(mine),
            "trade_days": len(trade_days),
            "trades_per_active_day": round(len(mine) / len(trade_days), 2) if trade_days else 0,
            "signals": len(sig_days.get(pair, ())),
            "signals_per_day": round(len(sig_days.get(pair, ())) / max(1, total_days), 2),
            "window_pnl": cal["window_pnl_by_coin"],
            "unseen_pnl": cal["coin"].get(pair, {}).get("unseen_pnl"),
            "unseen_n": cal["coin"].get(pair, {}).get("unseen_n", 0),
            "pnl_total": round(sum(t["pnl"] for t in mine), 2),
        }
        # trend: thin hour, first full month vs last full month with data
        a, b = thin[0], thin[2]
        rec_out["thin_trend_pct"] = round(100 * (b / a - 1), 0) if a and b else None
        if len(days) < total_days * 0.5:
            rec_out["class"] = "new or sparse"
        elif rec_out["thin_trend_pct"] is not None and rec_out["thin_trend_pct"] < -40:
            rec_out["class"] = "fading"
        elif rec_out["thin_trend_pct"] is not None and rec_out["thin_trend_pct"] > 25:
            rec_out["class"] = "rising"
        else:
            rec_out["class"] = "steady"
        out[pair] = rec_out

    (OUT / "coin_history.json").write_text(json.dumps(out, indent=1))

    print(f"{'coin':<9}{'days':>5}{'class':>14}{'rt%':>7}{'trades':>7}"
          f"{'perDay':>7}{'sig/day':>8}{'thin Sep':>10}{'thin Nov':>10}"
          f"{'trend':>7}{'pnl':>9}")
    print("-" * 96)
    for pair in KEYS:
        r = out.get(pair)
        if not r:
            print(f"{pair:<9} not in the hourly table")
            continue
        rt = f"{r['round_trip_pct']:.3f}" if r["round_trip_pct"] is not None else "-"
        print(f"{pair:<9}{r['days_with_volume']:>5}{r['class']:>14}{rt:>7}"
              f"{r['trades']:>7}{r['trades_per_active_day']:>7.1f}"
              f"{r['signals_per_day']:>8.2f}"
              f"{(r['thin_by_month'][0] or 0):>10,.0f}{(r['thin_by_month'][2] or 0):>10,.0f}"
              f"{(r['thin_trend_pct'] or 0):>6.0f}%{r['pnl_total']:>9,.0f}")

    print("\nclass counts")
    counts: dict[str, int] = {}
    for r in out.values():
        counts[r["class"]] = counts.get(r["class"], 0) + 1
    print("  " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))

    ranked = sorted((r for r in out.items() if r[1]["unseen_n"] >= 5),
                    key=lambda kv: kv[1]["unseen_pnl"] or 0)
    print("\nunseen halves, at least 5 unseen trades")
    for pair, r in ranked[:3]:
        print(f"  worst {pair:<11} {r['unseen_pnl']:>+8,.0f} over {r['unseen_n']:>2} trades")
    for pair, r in ranked[-3:][::-1]:
        print(f"  best  {pair:<11} {r['unseen_pnl']:>+8,.0f} over {r['unseen_n']:>2} trades")


if __name__ == "__main__":
    main()
