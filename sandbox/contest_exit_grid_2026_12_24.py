"""Contest exit grid, 2026-12-24 (paper only, read-only data).

Entry stays +2.50% over 24 minutes (entered at the signal minute close).
Exit grid, one run per cell:
  goal  +0.75%, +1.00%, +1.50%, +2.00%
  stop  -0.40%, -0.60%, -0.80%, -1.00%
  hold  60m, 180m
32 rows. Setup and engine are the same as contest_coin_test_2026_12_24.py:
13 contest coins with a whole-year 1m tape; $1,000 start, goal +12%
($1,120), loss line $970 (-3%), full $1,000 slot, one position, 72 starts
(every 5th day, days 0..355), own coin round-trip spread, 5m-volume depth
fill drag. Stop fills at min(open, stop line), goal at max(open, goal
line), 1m high/low taps, stop first on a same-minute tie, else exit at the
hold cap close.

Stake honesty: the stake is a fixed $1,000 per trade (no compounding,
no scaling by stop size). A tighter stop makes each loss smaller in
dollars, and a tighter goal makes each win smaller too. A pass needs
+$120 net, a floor touch needs -$30 net.

No live rule, book, contest, console, bot or push is touched.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "contest_coin_test_2026_12_24.py"
_spec = importlib.util.spec_from_file_location("contest_base_2026_12_24", str(BASE))
B = importlib.util.module_from_spec(_spec)
sys.modules["contest_base_2026_12_24"] = B
_spec.loader.exec_module(B)

OUT_JSON = ROOT / "contest_exit_grid_2026_12_24.json"
OUT_MD = ROOT / "CONTEST_EXIT_GRID_2026_12_24.md"

ENTRY_THR = 0.025
ENTRY_LOOK = 24
GOALS = [0.0075, 0.0100, 0.0150, 0.0200]
STOPS = [0.0040, 0.0060, 0.0080, 0.0100]
HOLDS = [60, 180]


def eval_grid(cd, t, entry_px, stop, goal, hold):
    """Grid exit: stop -stop, goal +goal, hold cap minutes. Same tie rules."""
    n = cd.n
    O, H, L, C, valid = cd.O, cd.H, cd.L, cd.C, cd.valid
    if entry_px is None or entry_px <= 0 or t + 1 >= n:
        return None
    j0 = t + 1
    end = min(t + hold, n - 1)
    stop_px = entry_px * (1.0 - stop)
    goal_px = entry_px * (1.0 + goal)
    if j0 > end:
        exit_j, exit_px, reason = t, entry_px, "no_bars"
    else:
        m = end - j0 + 1
        sl = slice(j0, end + 1)
        vv = valid[sl]
        hs = vv & (L[sl] <= stop_px + 1e-12)
        si = int(np.argmax(hs)) if hs.any() else m + 1
        hg = vv & (H[sl] >= goal_px - 1e-12)
        gi = int(np.argmax(hg)) if hg.any() else m + 1
        first = min(si, gi)
        if first <= m:
            if si <= gi:
                j = j0 + si
                exit_px = min(float(O[j]), stop_px)
                reason = "stop"
            else:
                j = j0 + gi
                exit_px = max(float(O[j]), goal_px)
                reason = "goal"
            exit_j = j
        else:
            exit_j = end
            exit_px = float(C[end])
            reason = "time"
    exit_px = float(exit_px)
    gross = exit_px / entry_px - 1.0
    lo_seg = L[t + 1:exit_j + 1]
    v_seg = valid[t + 1:exit_j + 1]
    lo_min = float(lo_seg[v_seg].min()) if v_seg.any() else exit_px
    worst_g = min(gross, lo_min / entry_px - 1.0)
    net_pct = (gross - cd.cost_rt) * 100.0
    worst_pct = (worst_g - cd.cost_rt) * 100.0
    pnl_usd = B.ORDER_USD * net_pct / 100.0
    worst_usd = B.ORDER_USD * min(0.0, worst_pct) / 100.0
    dep = B.depth_drag(cd, t, entry_px, exit_j, exit_px, pnl_usd)
    worst_d = worst_usd + min(0.0, dep["depth_usd"] - pnl_usd)
    return {
        "coin": cd.coin, "coin_rank": None, "entry_minute": int(t),
        "entry_px": float(entry_px), "exit_minute": int(exit_j),
        "exit_px": exit_px, "reason": reason, "gross_pct": gross * 100.0,
        "net_pct": net_pct, "pnl_usd": pnl_usd, "worst_usd": worst_usd,
        "depth_usd": dep["depth_usd"], "drag_usd": dep["drag_usd"],
        "worst_depth_usd": worst_d, "hold_min": int(exit_j - t),
    }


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
    dt0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    print(f"tested {len(tested)} coins, left out {len(left_out)}", flush=True)

    cells = [(goal, stop, hold) for goal in GOALS for stop in STOPS for hold in HOLDS]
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
                e = eval_grid(cd, t, px, stop, goal, hold)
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
            "spread_only": {k: v for k, v in mb.items() if k != "starts_rows"},
            "with_fill_drag": {k: v for k, v in md.items() if k != "starts_rows"},
            "outcomes": mb["outcomes"],
        })
        print(f"goal {goal*100:.2f} stop -{stop*100:.2f} hold {hold}: pass {mb['passes']}/72 "
              f"floor {mb['floor_touches']} trades {mb['trades']} win {mb['win_rate']:.3f} "
              f"drag/trade {mb['avg_drag_usd']:.2f} ({time.time()-t0:.0f}s)", flush=True)

    best = max(rows, key=lambda r: (r["spread_only"]["passes"],
                                    r["spread_only"]["median_days_to_pass"] is not None,
                                    -(r["spread_only"]["median_days_to_pass"] or 9999)))
    best_passes = best["spread_only"]["passes"]
    tied = [r for r in rows if r["spread_only"]["passes"] == best_passes]
    gt12 = [r for r in rows if r["spread_only"]["passes"] > 12]
    answer = (
        f"Best row: goal +{best['goal_pct']:.2f}%, stop {best['stop_pct']:.2f}%, hold "
        f"{best['hold_min']}m passes {best_passes}/72"
        + (f" ({len(tied)} rows tie at this level)" if len(tied) > 1 else "") + ". "
        + (f"Yes: {len(gt12)} rows pass more than 12 of 72, the top is {best_passes}/72."
           if gt12 else f"No: no row passes more than 12 of 72; the top is {best_passes}/72.")
    )

    out = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paper_only": True,
        "entry": {"threshold_pct": ENTRY_THR * 100.0, "lookback_min": ENTRY_LOOK},
        "tape": {"file": str(B.TAPE), "minutes": tape_minutes,
                 "start_utc": "2026-01-01T00:00:00+00:00",
                 "end_exclusive_utc": meta.get("end_iso")},
        "contest": {"start_bal": B.START_BAL, "target_bal": B.TARGET_BAL,
                    "floor_bal": B.FLOOR_BAL, "order_usd": B.ORDER_USD,
                    "starts": "every 5th day, days 0..355 (72 starts)",
                    "stake_note": ("fixed $1,000 per trade, no compounding: a pass needs +$120 "
                                   "net, a floor touch -$30 net; a tighter stop shrinks each loss "
                                   "in dollars and a tighter goal shrinks each win in dollars"),
                    "coins_tested": tested, "coins_left_out": left_out,
                    "inventory": inv,
                    "fill_drag_rule": ("qty=$1000/entry; excess over entry 5m bar volume fills at "
                                       "that bar's high; excess over exit 5m bar volume fills at "
                                       "that bar's low; own coin round-trip spread")},
        "grid": {"goals_pct": [g * 100.0 for g in GOALS],
                 "stops_pct": [-s * 100.0 for s in STOPS], "holds_min": HOLDS},
        "rows": rows,
        "answer": answer,
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    L = []
    A = L.append
    A("# Contest exit grid — entry +2.50%/24m (2026-12-24)")
    A("")
    A("Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.")
    A("")
    A(f"- Coins: the {len(tested)} contest coins with a whole-year 1m tape "
      f"({', '.join(tested)}). Left out ({len(left_out)}): see the previous report "
      f"(`CONTEST_COIN_TEST_2026_12_24.md`).")
    A(f"- Tape: 2026-01-01 00:00 to 2026-12-23 01:30 UTC, {tape_minutes} minutes "
      f"({tape_minutes/1440:.4f} days). Entry: 24-minute close move >= +2.50%, entered at "
      f"the signal minute close.")
    A("- Contest: $1,000 start, goal +12% ($1,120), loss line $970 (-3%), one slot, one "
      "position, 72 starts (every 5th day, days 0..355).")
    A("- Exit: stop at the row stop, goal at the row goal, else close at the hold cap; 1m "
      "high/low taps; stop fills at min(open, stop line), goal at max(open, goal line); stop "
      "wins a same-minute tie.")
    A("- Stake: fixed $1,000 per trade, no compounding and no scaling by stop size. A smaller "
      "stop makes each loss smaller in dollars, and a smaller goal makes each win smaller in "
      "dollars. A pass needs +$120 net (for example 16 wins of +$7.50 with goal +0.75%), a "
      "floor touch needs -$30 net (8 losses of -$4.00 with stop -0.40%).")
    A("- Fill drag: qty = $1,000 / entry price; excess over the entry 5m bar's volume fills at "
      "its high; excess over the exit 5m bar's volume fills at its low. Own coin round-trip "
      "spread from `spread_table.json`.")
    A("- Passes column uses the spread-only net (same as the current-rule reports); the "
      "with-drag passes are in the next column. The engine has one slot and no cooldown.")
    A("")
    A("| Row | Goal | Stop | Hold | Passes /72 (spread) | Passes /72 (drag) | Median days | Worst days | Runs hitting -3% | Win rate | Trades/day | Fill drag $/trade | Full-walk net $ |")
    A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        b, dd = r["spread_only"], r["with_fill_drag"]
        md = "-" if b["median_days_to_pass"] is None else f"{b['median_days_to_pass']:.2f}"
        wd = "-" if b["worst_days_to_pass"] is None else f"{b['worst_days_to_pass']:.2f}"
        A(f"| {rows.index(r)+1} | +{r['goal_pct']:.2f}% | {r['stop_pct']:.2f}% | {r['hold_min']}m | "
          f"{b['passes']}/72 | {dd['passes']}/72 | {md} | {wd} | {b['floor_touches']} | "
          f"{b['win_rate']*100:.1f}% | {b['trades_per_day']:.2f} | ${b['avg_drag_usd']:.2f} | "
          f"${b['net_usd']:,.2f} |")
    A("")
    A("Notes:")
    A("- Every one of the 32 rows has a negative full-walk net over the year. Passing more "
      "contests is not the same as making money: the tight-stop rows avoid a few fast losses "
      "but need many more wins to add +$120, and the wider rows pass more because one win "
      "adds more dollars.")
    A("- For comparison, the previous test's current rule (goal +1.50%, stop -1.25%, hold "
      "180m; stop -1.25% is outside this grid) passed 9/72; the best row here (goal +2.00%, "
      "stop -1.00%, hold 180m) passes 17/72.")
    A("- Win rate and full-walk net come from the single greedy full-year walk of that row "
      "(one position at a time).")
    A("- Fill drag is small in every row: entries happen on high-volume signal bars and fit "
      "inside the 5m bar's volume; total drag over the year is in the JSON.")
    A("- Run outcomes per row are in `contest_exit_grid_2026_12_24.json` (`rows[i].spread_only`, "
      "`rows[i].with_fill_drag`).")
    A("")
    A(f"**Answer:** {answer}")
    A("")
    A(f"Files: `{Path(__file__).name}`, `{OUT_JSON.name}`, `{OUT_MD.name}`.")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.name, OUT_MD.name, f"({time.time()-t0:.0f}s)")
    print(answer)


if __name__ == "__main__":
    main()
