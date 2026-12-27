"""Rotation awareness: is a coin in or out on each day, per slot?

Definition used everywhere in the sandbox:
  * a coin is IN on day D when its thin hour (10th percentile of hourly
    turnover) over the 7 days before D clears the slot;
  * the thin hour always comes from days before D, never from D itself.

Outputs sandbox/rotation.json and sandbox/rotation.csv, and prints the summary:
coins in per day, how often the set changes, how long a coin stays in.
"""
from __future__ import annotations

import csv
import json
import sqlite3
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

SB = Path(__file__).resolve().parent / "sandbox.db"
OUT = Path(__file__).resolve().parent
START = datetime(2026, 9, 21, tzinfo=timezone.utc)
END = datetime(2026, 12, 14, tzinfo=timezone.utc)
LOOKBACK_DAYS = 7
SLOTS = (1000, 2500, 5000)
KEYS = ["XRPUSD", "SOLUSD", "HYPEUSD", "SUIUSD", "AVAXUSD", "UNIUSD", "ADAUSD",
        "NEARUSD", "TAOUSD", "TRXUSD", "BTCUSD", "ETHUSD", "ZECUSD"]


def p10(vals: list[float]) -> float:
    vals = sorted(vals)
    return vals[max(0, int(round(0.10 * (len(vals) - 1))))]


def main() -> None:
    con = sqlite3.connect(SB)
    rows = con.execute("SELECT pair, hour_ts, turnover_usd FROM depth_hourly").fetchall()
    con.close()
    by_pair: dict[str, list[tuple[int, float]]] = {}
    for pair, hour, turn in rows:
        by_pair.setdefault(pair, []).append((hour, turn))
    for v in by_pair.values():
        v.sort()

    days = []
    d = START
    while d < END:
        days.append(d)
        d += timedelta(days=1)

    # state[slot][pair][day] = True/False/None
    state: dict[int, dict[str, list[bool | None]]] = {s: {} for s in SLOTS}
    thin: dict[str, list[float | None]] = {p: [] for p in by_pair}
    for pair, series in by_pair.items():
        hours = [h for h, _ in series]
        for slot in SLOTS:
            state[slot][pair] = []
        for day in days:
            lo = int((day - timedelta(days=LOOKBACK_DAYS)).timestamp())
            hi = int(day.timestamp())
            vals = [t for h, t in series if lo <= h < hi]
            t = p10(vals) if len(vals) >= 24 else None
            thin[pair].append(t)
            for slot in SLOTS:
                state[slot][pair].append(None if t is None else t >= slot)

    out = {"rule": f"in when the trailing {LOOKBACK_DAYS}-day thin hour clears the slot",
           "days": [x.strftime("%Y-%m-%d") for x in days], "slots": {}}
    (OUT / "rotation.csv").write_text("")  # replaced below

    print(f"days {days[0]:%Y-%m-%d} -> {days[-1]:%Y-%m-%d}  coins {len(by_pair)}  "
          f"lookback {LOOKBACK_DAYS}d")
    for slot in SLOTS:
        per_day = []
        usable = []
        for i, day in enumerate(days):
            in_set = {p for p in by_pair if state[slot][p][i]}
            known_n = sum(1 for p in by_pair if state[slot][p][i] is not None)
            per_day.append(in_set)
            usable.append(known_n >= 0.5 * len(by_pair))
        first_ok = next(i for i, ok in enumerate(usable) if ok)
        counts = [len(per_day[i]) for i in range(first_ok, len(per_day))]
        changes = [len(per_day[i] ^ per_day[i - 1])
                   for i in range(first_ok + 1, len(per_day))]
        idx = range(first_ok, len(days))
        always = [p for p in by_pair if all(state[slot][p][i] for i in idx)]
        never = [p for p in by_pair if not any(state[slot][p][i] for i in idx)]
        sometimes = [p for p in by_pair if p not in always and p not in never]
        # run lengths
        runs = []
        for p in by_pair:
            run = 0
            for i in idx:
                if state[slot][p][i]:
                    run += 1
                elif run:
                    runs.append(run)
                    run = 0
            if run:
                runs.append(run)
        key_always = [p for p in KEYS if all(state[slot][p][i] for i in idx)]
        key_never = [p for p in KEYS if not any(state[slot][p][i] for i in idx)]
        key_share = {p: round(100 * sum(1 for i in idx if state[slot][p][i]) / len(idx))
                     for p in KEYS}
        out["slots"][str(slot)] = {
            "coins_in_typical_day": round(statistics.median(counts), 1),
            "min_in": min(counts), "max_in": max(counts),
            "mean_set_change_per_day": round(statistics.mean(changes), 2),
            "days_set_changed": sum(1 for c in changes if c > 0),
            "always_in": len(always), "never_in": len(never), "sometimes_in": len(sometimes),
            "median_stay_days": statistics.median(runs) if runs else 0,
            "key_always_in": key_always, "key_never_in": key_never,
            "key_days_in_pct": key_share,
            "usable_from": days[first_ok].strftime("%Y-%m-%d"),
        }
        print(f"\nslot ${slot:,}")
        print(f"  coins in on a typical day: {statistics.median(counts):.0f} "
              f"(min {min(counts)}, max {max(counts)})")
        print(f"  set changed on {sum(1 for c in changes if c > 0)}/{len(changes)} days, "
              f"mean {statistics.mean(changes):.1f} coins swapped per day")
        print(f"  always in {len(always)}, never in {len(never)}, sometimes in {len(sometimes)}")
        print(f"  median stay {statistics.median(runs) if runs else 0:.0f} days "
              f"({len(runs)} runs)")
        print(f"  13 requested: always {[p[:-3] for p in key_always]} | "
              f"never {[p[:-3] for p in key_never]}")
        print("  days in, % of period: " + ", ".join(
            f"{p[:-3]} {key_share[p]:.0f}" for p in KEYS))

    (OUT / "rotation.json").write_text(json.dumps(out, indent=1))

    with (OUT / "rotation.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["day", "pair", "thin_hour_usd"] + [f"in_{s}" for s in SLOTS])
        for i, day in enumerate(days):
            for pair in sorted(by_pair):
                w.writerow([day.strftime("%Y-%m-%d"), pair,
                            round(thin[pair][i], 2) if thin[pair][i] is not None else "",
                            *[int(state[s][pair][i]) if state[s][pair][i] is not None else ""
                              for s in SLOTS]])


if __name__ == "__main__":
    main()
