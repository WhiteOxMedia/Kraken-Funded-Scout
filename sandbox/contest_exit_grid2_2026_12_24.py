"""Contest exit grid refinement, 2026-12-24 (paper only, read-only data).

Entry stays +2.50% over 24 minutes on the 13 contest coins with a
whole-year 1m tape. Grid around the previous winner (+2.00% goal,
-1.00% stop, 180m hold), 24 rows:
  goal  +1.75%, +2.00%, +2.25%, +2.50%
  stop  -1.00%, -1.25%, -1.50%
  hold  180m, 360m
Contest setup and engine are the same as the two previous reports.
This time every row uses honest fills: own coin round-trip spread plus
the 5m-volume depth drag (spread-only passes are shown too, for check).

Also for the best row:
  * $20 restart fee: 72 starts x $20 = $1,440 fees; cost per passed
    contest = $1,440 / passes.
  * passes per quarter (by start date) to show if passes are spread over
    the year or come from a few months.
  * hold 180m vs 360m effect on the runs that hit the -3% line.

No live rule, book, contest, console, bot or push is touched.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "contest_coin_test_2026_12_24.py"
GRID1 = ROOT / "contest_exit_grid_2026_12_24.py"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


B = _load("contest_base_2026_12_24", BASE)
G = _load("contest_grid1_2026_12_24", GRID1)

OUT_JSON = ROOT / "contest_exit_grid2_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_EXIT_GRID2_2026_12_24.md"

ENTRY_THR = 0.025
GOALS = [0.0175, 0.0200, 0.0225, 0.0250]
STOPS = [0.0100, 0.0125, 0.0150]
HOLDS = [180, 360]
RESTART_FEE = 20.0
N_STARTS = 72
PREV_BEST_PASSES = 17


def quarter_of(start_day):
    d = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=int(start_day))
    return f"Q{(d.month - 1) // 3 + 1}"


def main():
    t0 = time.time()
    coins54 = B.contest_coins_54()
    assert len(coins54) == 54, len(coins54)
    spreads = B.load_spread()
    inv = B.data_inventory(coins54)
    tested = [c for c in coins54 if inv[c]["status"] == "tested"]
    left_out = [c for c in coins54 if inv[c]["status"] == "left_out"]
    z = np.load(str(B.TAPE))
    meta = json.loads(B.TAPE_META.read_text(encoding="utf-8")) if B.TAPE_META.exists() else {}
    tape_minutes = int(meta.get("minutes", len(z["ADAUSD_C"])))
    print(f"tested {len(tested)} coins, left out {len(left_out)}", flush=True)

    cells = [(g, s, h) for g in GOALS for s in STOPS for h in HOLDS]
    trades = {c: [] for c in cells}
    for coin in tested:
        coin_rank = coins54.index(coin)
        C = z[coin + "_C"].astype(np.float64)
        O = z[coin + "_O"].astype(np.float64)
        H = z[coin + "_H"].astype(np.float64)
        L = z[coin + "_L"].astype(np.float64)
        V = z[coin + "_V"].astype(np.float64)
        OK = z[coin + "_OK"].astype(bool)
        valid = OK & np.isfinite(C) & (C > 0) & np.isfinite(O) & (O > 0) \
            & np.isfinite(H) & (H > 0) & np.isfinite(L) & (L > 0)
        cost = spreads.get(coin, 0.0008)
        cd = B.CoinData(coin, O, H, L, C, V, valid, cost)
        cand = np.flatnonzero(np.isfinite(cd.move24) & (cd.move24 >= ENTRY_THR))
        cand = cand[(cand >= B.START_H) & (cand < cd.n - 2)]
        for t in cand:
            t = int(t)
            px = float(C[t])
            for (goal, stop, hold) in cells:
                e = G.eval_grid(cd, t, px, stop, goal, hold)
                if e is None:
                    continue
                e["coin_rank"] = coin_rank
                trades[(goal, stop, hold)].append(e)
        print(f"  {coin}: cands={len(cand)} ({time.time()-t0:.0f}s)", flush=True)

    rows = []
    for (goal, stop, hold) in cells:
        tr = trades[(goal, stop, hold)]
        mb = B.row_metrics(tr, tape_minutes, use_depth=False)
        md = B.row_metrics(tr, tape_minutes, use_depth=True)
        rows.append({
            "goal_pct": goal * 100.0, "stop_pct": -stop * 100.0, "hold_min": hold,
            "honest_fills": {k: v for k, v in md.items() if k != "starts_rows"},
            "spread_only": {k: v for k, v in mb.items() if k != "starts_rows"},
            "starts_rows": md["starts_rows"],
            "outcomes": md["outcomes"],
        })
        print(f"goal {goal*100:.2f} stop -{stop*100:.2f} hold {hold}: honest pass "
              f"{md['passes']}/72 (spread {mb['passes']}/72) floor {md['floor_touches']} "
              f"win {md['win_rate']:.3f} ({time.time()-t0:.0f}s)", flush=True)

    best = max(rows, key=lambda r: (r["honest_fills"]["passes"],
                                    r["honest_fills"]["median_days_to_pass"] is not None,
                                    -(r["honest_fills"]["median_days_to_pass"] or 9999)))
    bp = best["honest_fills"]["passes"]
    tied = [r for r in rows if r["honest_fills"]["passes"] == bp]
    max_passes = max(r["honest_fills"]["passes"] for r in rows)
    beats_prev = max_passes > PREV_BEST_PASSES

    # 1. restart fee cost per passed contest for the best row
    fees_total = RESTART_FEE * N_STARTS
    fee_per_pass = fees_total / bp if bp else None

    # 2. passes per quarter for the best row
    q = {"Q1": 0, "Q2": 0, "Q3": 0, "Q4": 0}
    q_starts = {"Q1": 0, "Q2": 0, "Q3": 0, "Q4": 0}
    for sr in best["starts_rows"]:
        k = quarter_of(sr["start_day"])
        q_starts[k] += 1
        if sr["pass"]:
            q[k] += 1
    quarters = {k: {"starts": q_starts[k], "passes": q[k]} for k in ("Q1", "Q2", "Q3", "Q4")}

    # 3. hold 180 vs 360 effect on -3% hits
    hold_cmp = []
    idx = {(r["goal_pct"], r["stop_pct"], r["hold_min"]): r for r in rows}
    diffs = []
    for g in GOALS:
        for s in STOPS:
            a = idx[(g * 100.0, -s * 100.0, 180)]["honest_fills"]
            b = idx[(g * 100.0, -s * 100.0, 360)]["honest_fills"]
            d = b["floor_touches"] - a["floor_touches"]
            diffs.append(d)
            hold_cmp.append({
                "goal_pct": g * 100.0, "stop_pct": -s * 100.0,
                "floor_180": a["floor_touches"], "floor_360": b["floor_touches"],
                "floor_diff_360_minus_180": d,
                "passes_180": a["passes"], "passes_360": b["passes"],
            })
    avg_diff = float(np.mean(diffs))

    answer = (
        f"Best row: goal +{best['goal_pct']:.2f}%, stop {best['stop_pct']:.2f}%, hold "
        f"{best['hold_min']}m passes {bp}/72 with honest fills"
        + (f" (spread only {best['spread_only']['passes']}/72)" if best["spread_only"]["passes"] != bp else "")
        + (f"; {len(tied)} rows tie at this level" if len(tied) > 1 else "")
        + ". "
        + (f"Yes: a row beats 17 of 72 (top is {max_passes}/72)." if beats_prev
           else f"No row beats 17 of 72 (top is {max_passes}/72).")
    )

    out = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "entry": {"threshold_pct": ENTRY_THR * 100.0, "lookback_min": 24},
        "tape": {"file": str(B.TAPE), "minutes": tape_minutes,
                 "start_utc": "2026-01-01T00:00:00+00:00",
                 "end_exclusive_utc": meta.get("end_iso")},
        "contest": {"start_bal": B.START_BAL, "target_bal": B.TARGET_BAL,
                    "floor_bal": B.FLOOR_BAL, "order_usd": B.ORDER_USD,
                    "starts": "every 5th day, days 0..355 (72 starts)",
                    "coins_tested": tested, "coins_left_out": left_out,
                    "inventory": inv,
                    "exit_fills": ("stop at min(open, stop line), goal at max(open, goal line), "
                                   "1m high/low taps, stop first on a same-minute tie, else "
                                   "hold-cap close"),
                    "fill_drag_rule": ("own coin round-trip spread; qty=$1000/entry; excess over "
                                       "entry 5m bar volume fills at that bar's high; excess over "
                                       "exit 5m bar volume fills at that bar's low"),
                    "primary": "honest_fills (spread + fill drag)"},
        "grid": {"goals_pct": [g * 100.0 for g in GOALS],
                 "stops_pct": [-s * 100.0 for s in STOPS], "holds_min": HOLDS},
        "rows": rows,
        "best_row": {"goal_pct": best["goal_pct"], "stop_pct": best["stop_pct"],
                     "hold_min": best["hold_min"], "passes": bp,
                     "spread_only_passes": best["spread_only"]["passes"]},
        "restart_fee": {"fee_usd": RESTART_FEE, "starts": N_STARTS, "fees_total_usd": fees_total,
                        "passes": bp, "cost_per_pass_usd": round(fee_per_pass, 2) if fee_per_pass else None},
        "passes_per_quarter": quarters,
        "hold_180_vs_360": {"pairs": hold_cmp, "avg_floor_diff_360_minus_180": avg_diff,
                            "best_row_floor_180": idx[(best["goal_pct"], best["stop_pct"], 180)]["honest_fills"]["floor_touches"],
                            "best_row_floor_360": idx[(best["goal_pct"], best["stop_pct"], 360)]["honest_fills"]["floor_touches"]},
        "answer": answer,
        "max_passes": max_passes,
        "beats_prev_best_17": bool(beats_prev),
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    L = []
    A = L.append
    A("# Contest exit grid refinement — entry +2.50%/24m (2026-12-24)")
    A("")
    A("Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.")
    A("")
    A(f"- Coins: the {len(tested)} contest coins with a whole-year 1m tape "
      f"({', '.join(tested)}). Left out ({len(left_out)}): see `CONTEST_COIN_TEST_2026_12_24.md`.")
    A(f"- Tape: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, {tape_minutes} minutes "
      f"({tape_minutes/1440:.4f} days). Entry: 24-minute close move >= +2.50%, entered at "
      f"the signal minute close.")
    A("- Contest: $1,000 start, goal +12% ($1,120), loss line $970 (-3%), one slot, one "
      "position, 72 starts (every 5th day, days 0..355), fixed $1,000 stake per trade.")
    A("- Exit: stop at the row stop, goal at the row goal, else close at the hold cap; 1m "
      "high/low taps; stop fills at min(open, stop line), goal at max(open, goal line); stop "
      "wins a same-minute tie.")
    A("- Honest fills: own coin round-trip spread plus the 5m-volume depth drag (excess over "
      "the entry 5m bar volume fills at its high; excess over the exit 5m bar volume fills at "
      "its low). The main columns use honest fills; the spread-only passes are shown next to "
      "them for check.")
    A("")
    A("| Row | Goal | Stop | Hold | Passes /72 (honest fills) | Passes /72 (spread only) | Median days | Worst days | Runs hitting -3% | Win rate | Trades/day | Fill drag $/trade | Full-walk net $ |")
    A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i, r in enumerate(rows):
        h, s = r["honest_fills"], r["spread_only"]
        md = "-" if h["median_days_to_pass"] is None else f"{h['median_days_to_pass']:.2f}"
        wd = "-" if h["worst_days_to_pass"] is None else f"{h['worst_days_to_pass']:.2f}"
        A(f"| {i+1} | +{r['goal_pct']:.2f}% | {r['stop_pct']:.2f}% | {r['hold_min']}m | "
          f"{h['passes']}/72 | {s['passes']}/72 | {md} | {wd} | {h['floor_touches']} | "
          f"{h['win_rate']*100:.1f}% | {h['trades_per_day']:.2f} | ${h['avg_drag_usd']:.2f} | "
          f"${h['net_usd']:,.2f} |")
    A("")
    A("## Best row: the three questions")
    A("")
    A(f"Best row: goal +{best['goal_pct']:.2f}%, stop {best['stop_pct']:.2f}%, hold "
      f"{best['hold_min']}m — passes {bp}/72 with honest fills "
      f"(spread only {best['spread_only']['passes']}/72).")
    A("")
    A(f"1. **$20 restart fee.** 72 starts x $20 = ${fees_total:,.0f} in fees. "
      f"${fees_total:,.0f} / {bp} passes = "
      + (f"**${fee_per_pass:,.2f} per passed contest**." if fee_per_pass else "no passes."))
    A(f"2. **Passes per quarter (best row).** "
      + ", ".join(f"{k}: {quarters[k]['passes']} of {quarters[k]['starts']} starts" for k in ("Q1", "Q2", "Q3", "Q4"))
      + ". " + ("Passes are spread across the year." if min(q.values()) > 0 and max(q.values()) - min(q.values()) <= max(2, bp // 3)
                else ("Passes come from a few months, not evenly through the year." if max(q.values()) - min(q.values()) > max(2, bp // 3) else
                      "Some quarters have no passes; passes are not steady across the year.")))
    A(f"3. **Hold 180m vs 360m and -3% hits.** Across the 12 matched goal/stop pairs, the "
      f"360m hold changes the runs hitting -3% by {avg_diff:+.2f} on average "
      f"(range {min(diffs):+d} to {max(diffs):+d}). For the best row: 180m hold "
      f"{idx[(best['goal_pct'], best['stop_pct'], 180)]['honest_fills']['floor_touches']}/72 "
      f"starts hit -3%, 360m hold "
      f"{idx[(best['goal_pct'], best['stop_pct'], 360)]['honest_fills']['floor_touches']}/72. "
      + ("A longer hold adds -3% hits." if avg_diff > 0.5 else
         ("A longer hold cuts -3% hits." if avg_diff < -0.5 else
          "A longer hold makes almost no difference to the -3% hits (it mostly turns long trades into time exits or lets them reach the goal).")))
    A("")
    A("| Goal | Stop | Runs hitting -3%, 180m | Runs hitting -3%, 360m | Change (360 - 180) | Passes 180m | Passes 360m |")
    A("|---:|---:|---:|---:|---:|---:|---:|")
    for hc in hold_cmp:
        A(f"| +{hc['goal_pct']:.2f}% | {hc['stop_pct']:.2f}% | {hc['floor_180']} | {hc['floor_360']} | "
          f"{hc['floor_diff_360_minus_180']:+d} | {hc['passes_180']} | {hc['passes_360']} |")
    A("")
    A(f"**Answer:** {answer}")
    A("")
    A(f"Files: `{Path(__file__).name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_MD.name, f"({time.time()-t0:.0f}s)")
    print(answer)


if __name__ == "__main__":
    main()
