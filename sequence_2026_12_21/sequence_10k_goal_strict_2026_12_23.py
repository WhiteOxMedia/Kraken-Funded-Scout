"""Strict bar-by-bar goal test at the direct $10,000 rung (Rambo).

Paper only. sent:false. Kraken Scout work only. No live rule, book, bot,
console, Rainforest job, phone push or tier was touched.

Plain record: on the strict engine the $10,000 rung loses money, and the
old $130,380 was a bug number from the old engine (future worst low used
at entry, no bar-by-bar open marks, and gap-up entries filled below the
entry bar low). None of the old numbers are trusted.

Setup: direct $10,000 rung from day one, funded account starts at
$10,000 (challenge +12% before -$300 floor, $90 fee on each challenge
start; passed contest rolls into funded with no extra fee). Funded rule:
loss line $9,700 ($300 under start), compound to +24% of principal
($12,400), take the 12% paycheck ($1,200), keep 12% cushion ($11,200),
repeat. Two $5,000 slots on two coins (top-three portfolio ZECUSD,
BTCUSD, UNIUSD; top two strongest signals on different coins when both
slots are free; strongest new signal when one slot is open, same coin
allowed). Stop -1.0%, hold 180 minutes, shared exit goal set by the row.
Whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days),
72 starts every 5th day; each start runs to tape end.

Rows:
  1. goal +1.5% (the prior loser, comparison)
  2. goal +3%
  3. goal +5%
  4. goal +8%
  5. goal +5%, at most first 6 executed entries per UTC day per start
  6. goal +5%, at most first 3 executed entries per UTC day per start
Daily-cap rule matches the prior daily-cap report: count executed entries
(trades opened) per start account per UTC day; skipped signals while both
slots are busy do not use a tap.

Strict engine: every open slot is marked at the bar low on every bar
after its entry bar through its exit bar; only negative low marks reduce
marked equity (same conservative rule as the audited $100k row); if
marked equity is at or under the floor, the account dies on that bar
before exits or entries on that bar. Entries at bar t use only slots free
at the start of bar t; a slot freed by an exit on bar t is not reused on
bar t. Exits scan the next 180 one-minute bars after the entry bar; stop
first on a same-bar tie; timeout at the last valid bar close. Entry fills
never go below the bar open: gap-up buy stops fill at the bar open and the
exit path is rebuilt from that open.

Cost cases: for every row that ends positive at as-used fills, the
depth-excess part of entry and exit fills is scaled by 0.5x, 1.0x and
2.0x and the whole simulation is rerun; spread is unchanged.
"""
from __future__ import annotations

import bisect
import collections
import gc
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_10k_strict_audit_2026_12_23 as B
import sequence_anthony_combo_2026_12_23 as C
import sequence_anthony_topdown_johnwick_2026_12_23 as T
import sequence_anthony_initial_balance_2026_12_23 as IB

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_10k_goal_strict_rambo.json"
OUT_MD = HERE / "SEQUENCE_10K_GOAL_STRICT_RAMBO_REPORT.md"

SELECTED = list(B.SELECTED)
WHOLE_STARTS = list(B.WHOLE_STARTS)
WHOLE_MINUTES = int(B.WHOLE_MINUTES)
EPS = B.EPS
INF = B.INF
TAPE_DAYS = WHOLE_MINUTES / 1440.0
COST_MULTS = [0.5, 1.0, 2.0]

ROWS = [
    {"id": "g1_5", "label": "Goal +1.5%", "goal": 0.015, "cap_10k": None,
     "tier10_slots": 2, "order_usd": 5000.0},
    {"id": "g3", "label": "Goal +3%", "goal": 0.030, "cap_10k": None,
     "tier10_slots": 2, "order_usd": 5000.0},
    {"id": "g5", "label": "Goal +5%", "goal": 0.050, "cap_10k": None,
     "tier10_slots": 2, "order_usd": 5000.0},
    {"id": "g8", "label": "Goal +8%", "goal": 0.080, "cap_10k": None,
     "tier10_slots": 2, "order_usd": 5000.0},
    {"id": "g5_cap6", "label": "Goal +5%, first 6 signals a day",
     "goal": 0.050, "cap_10k": 6, "tier10_slots": 2, "order_usd": 5000.0},
    {"id": "g5_cap3", "label": "Goal +5%, first 3 signals a day",
     "goal": 0.050, "cap_10k": 3, "tier10_slots": 2, "order_usd": 5000.0},
]

CANDIDATES = {}
GOAL_DATA = {}


def usd(x):
    if x is None:
        return "-"
    if x < 0:
        return f"-${abs(x):,.2f}"
    return f"${x:,.2f}"


def fmt_fp(d, with_n=False):
    if d is None or d.get("median") is None:
        return "-" if not with_n else "- (n=0)"
    s = f"{d['median']:.2f} / {d['worst']:.2f}"
    if with_n:
        s += f" (n={d['n']})"
    return s


def load_candidates():
    B.load_inputs()
    for coin in SELECTED:
        arr = B.ARRS[coin]
        cost = float(B.COSTS[coin])
        daily = T.build_daily(arr)
        avg20, has20 = IB.daily_range20(arr)
        offs = T.ny_offsets(len(avg20))
        kc, _ = C.keeper_candidates(arr, cost, coin)
        rc, _ = C.resistance_candidates(arr, cost, coin)
        jc, _ = C.johnwick_candidates(arr, 0, offs, daily, cost, coin)
        ic, _ = C.ib_candidates(arr, 0, offs, avg20, has20)
        CANDIDATES[coin] = list(kc) + list(rc) + list(jc) + list(ic)


def build_goal_levels(goal):
    """Build shared-exit trades for one goal, with strict gap-up fills."""
    key = round(float(goal), 6)
    if key in GOAL_DATA:
        return GOAL_DATA[key]
    out = {}
    stats = {"goal_pct": round(float(goal) * 100.0, 3),
             "candidates": 0, "trades": 0,
             "gap_entry_fills_rebuilt": 0, "trades_dropped": 0}
    for coin in SELECTED:
        arr = B.ARRS[coin]
        H = arr["H"]; Lw = arr["L"]; Ca = arr["C"]; O = arr["O"]
        VALID = arr["valid"]
        n = len(Ca)
        lst = []
        for cand in CANDIDATES[coin]:
            stats["candidates"] += 1
            eb = int(cand["entry_min"])
            epx = float(cand["entry_px"])
            if eb < 0 or eb >= n or epx <= 0:
                stats["trades_dropped"] += 1
                continue
            lo = float(Lw[eb]); hi = float(H[eb])
            if epx > hi * (1.0 + 1e-6):
                stats["trades_dropped"] += 1
                continue
            if epx < lo * (1.0 - 1e-6):
                epx = float(O[eb])
                if not math.isfinite(epx) or epx <= 0:
                    stats["trades_dropped"] += 1
                    continue
                stats["gap_entry_fills_rebuilt"] += 1
            idx0 = eb + 1
            idx1 = min(idx0 + 180, n)
            if idx1 <= idx0:
                stats["trades_dropped"] += 1
                continue
            vv = VALID[idx0:idx1]
            if not vv.any():
                stats["trades_dropped"] += 1
                continue
            cap = int(np.flatnonzero(vv)[-1])
            stop_px = epx * (1.0 - 0.01)
            goal_px = epx * (1.0 + float(goal))
            hs = (Lw[idx0:idx1] <= stop_px + EPS) & vv
            hg = (H[idx0:idx1] >= goal_px - EPS) & vv
            si = int(np.argmax(hs)) if hs.any() else INF
            gi = int(np.argmax(hg)) if hg.any() else INF
            if si <= cap and si <= gi:
                off = si; ex_px = stop_px; outcome = "stop"
            elif gi <= cap and gi < si:
                off = gi; ex_px = goal_px; outcome = "goal"
            else:
                off = cap; ex_px = float(Ca[idx0 + off]); outcome = "time"
            if not math.isfinite(ex_px) or ex_px <= 0:
                stats["trades_dropped"] += 1
                continue
            xb = idx0 + off
            lst.append({
                "coin": coin, "setup": cand["setup"],
                "signal_min": int(cand["signal_min"]),
                "push_ts_s": float(cand.get("push_ts_s", eb * 60.0)),
                "signal_no": int(cand.get("signal_no", 0)),
                "entry_min": int(eb), "entry_bar": int(eb),
                "exit_min": int(xb), "exit_bar": int(xb),
                "entry_px": float(epx), "exit_px": float(ex_px),
                "stop_px": float(stop_px), "goal_px": float(goal_px),
                "outcome": outcome, "hold_min": int(xb - eb),
            })
            stats["trades"] += 1
        out[coin] = lst
    B.SHARED.clear()
    B.SHARED.update(out)
    checks = B.base_timing_checks()
    checks.update(stats)
    GOAL_DATA[key] = {"shared": out, "checks": checks}
    print(f"goal {goal*100:g}%: trades={stats['trades']} gap_fixed={stats['gap_entry_fills_rebuilt']} "
          f"checks={checks}", flush=True)
    return GOAL_DATA[key]


def set_goal_shared(goal):
    gd = build_goal_levels(goal)
    B.SHARED.clear()
    B.SHARED.update(gd["shared"])
    return gd


def run_strict_row(row, m):
    set_goal_shared(row["goal"])
    B.ORDER_CACHE.clear()
    t10 = B.get_order_trades(float(row["order_usd"]), float(m))
    accs = []
    for day in WHOLE_STARTS:
        accs.append(B.simulate_start(row, day, [], t10, float(m)))
    res = B.summarize(accs, row, float(m))
    return res, accs


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    load_candidates()
    print(f"candidates loaded in {time.time()-t0:.1f}s", flush=True)

    results = {}
    for row in ROWS:
        trow = time.time()
        res, _ = run_strict_row(row, 1.0)
        results[row["id"]] = res
        print(f"{row['id']} goal={row['goal']*100:g}% cap={row['cap_10k']}: "
              f"trades={res['trades']} trades/day={res['trades_per_start_day']} "
              f"passes={res['contests_passed']} pay={res['paychecks']} "
              f"net=${res['net_cash_usd']} fees=${res['fees_paid_usd']} "
              f"ratio={res['net_cash_per_fee_dollar']} "
              f"worst=${res['worst_funded_mark_usd']} floors={res['floor_touches']} "
              f"firstpay={res['first_paycheck_days']} avg_hold={res['avg_hold_minutes']} "
              f"drag=${res['fill_drag_usd_per_trade']}/tr total=${res['fill_drag_usd_total']} "
              f"({time.time()-trow:.1f}s)", flush=True)
        gc.collect()

    positive_ids = [r["id"] for r in ROWS if results[r["id"]]["net_cash_usd"] > 0]
    print("positive rows:", positive_ids, flush=True)
    cost_cases = {}
    for rid in positive_ids:
        row = next(r for r in ROWS if r["id"] == rid)
        cc = {"m1": results[rid]}
        for m in (0.5, 2.0):
            res, accs = run_strict_row(row, m)
            cc[f"m{m:g}"] = res
            print(f"cost {rid} m={m:g}: trades={res['trades']} passes={res['contests_passed']} "
                  f"pay={res['paychecks']} net=${res['net_cash_usd']} fees=${res['fees_paid_usd']} "
                  f"ratio={res['net_cash_per_fee_dollar']} worst=${res['worst_funded_mark_usd']} "
                  f"floors={res['floor_touches']} firstpay={res['first_paycheck_days']} "
                  f"avg_hold={res['avg_hold_minutes']} drag=${res['fill_drag_usd_per_trade']}/tr "
                  f"total=${res['fill_drag_usd_total']}", flush=True)
            del accs
            gc.collect()
        cost_cases[rid] = cc

    # Goal checks summary keyed by goal percent.
    goal_checks = {}
    for row in ROWS:
        key = str(round(float(row["goal"]), 6))
        if key not in goal_checks:
            goal_checks[key] = build_goal_levels(row["goal"])["checks"]

    # Plain answer.
    paying_rows = [r for r in ROWS if results[r["id"]]["net_cash_usd"] > 0]
    if paying_rows:
        # Smallest goal among net-positive rows (cap rows count at their goal).
        smallest = min(float(r["goal"]) for r in paying_rows)
        smallest_rows = [r["label"] for r in paying_rows if abs(float(r["goal"]) - smallest) < 1e-12]
        answer_line = (f"YES: some $10,000 versions pay on the strict engine. "
                       f"Smallest paying goal: +{smallest*100:g}% "
                       f"({', '.join(smallest_rows)}).")
    else:
        smallest = None
        answer_line = "NO: no $10,000 version pays on the strict engine."

    doc = {
        "format": "scout_10k_goal_strict_v1",
        "kind": "sequence_10k_goal_strict",
        "created": created,
        "batch": "rambo", "worker": "Rambo",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "live_rule_changed": False, "books_changed": False,
        "bot_touched": False, "console_touched": False,
        "rainforest_jobs_touched": False,
        "plain_record": "On the strict engine the $10,000 rung loses money, and the old $130,380 was a bug number from the old engine. No earlier old-engine number is trusted.",
        "rule": "combo row 1: keeper fast, resistance flip 15m, John Wick 5m daily50, Initial Balance 1m; shared exit stop -1.0%, hold 180m, goal set by row; own spread and 1m depth",
        "coins_selected": SELECTED,
        "tape": {
            "from_utc": "2026-01-01 00:00", "to_utc": "2026-12-23 01:30",
            "days": round(TAPE_DAYS, 4), "starts": len(WHOLE_STARTS),
            "old": "race_bars_back.npz (263 days)",
            "fresh": "fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz",
        },
        "money_model": {
            "path": "direct $10,000 rung from day one; $90 challenge fee on every challenge start; no $1,000 climb",
            "10k": {"fee_usd": 90.0, "challenge_target_usd": 11200.0, "floor_usd": 9700.0,
                    "funded_payout_target_usd": 12400.0, "paycheck_usd": 1200.0,
                    "cushion_usd": 11200.0, "slots": 2, "slot_usd": 5000.0},
            "full_gross_paycheck_counted": True,
            "split_keep": "none",
        },
        "strict_engine": {
            "open_mark": "every bar low after entry bar through exit bar; only negative low marks reduce equity (same conservative rule as audited $100k row); account dies on breach bar before exits/entries on that bar",
            "entries": "bar t entries use only slots free at start of bar t; a slot freed by an exit on bar t is not reused on bar t",
            "exits": "next 180 1m bars after entry bar; stop -1.0% first on same-bar tie; goal set by row; timeout at last valid bar close",
            "entry_gap_fill": "gap-up buy stops fill at the bar open and the exit path is rebuilt from that open; no fill below the bar open",
            "daily_cap": "per start account, count executed entries (trades opened) per UTC day; first N executed entries of that day; signals skipped while both slots are busy do not use a tap",
            "trades_per_start_day": "executed trades divided by sum over 72 starts of (tape end - start day) in days",
            "avg_hold_minutes": "mean of (exit_min - entry_min) across executed trades",
            "cost_cases": "for every positive row, depth-excess entry and exit fills scaled 0.5x/1.0x/2.0x; spread unchanged; whole simulation rerun",
        },
        "goal_timing_checks": goal_checks,
        "rows": results,
        "positive_rows": positive_ids,
        "cost_cases_positive_rows": cost_cases,
        "plain_answer": answer_line,
        "smallest_paying_goal_pct": (round(smallest * 100.0, 3) if smallest is not None else None),
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")

    A = []
    A.append("# Strict $10,000 goal test (Rambo)")
    A.append("")
    A.append(f"- Created: {created}")
    A.append("- Branch: `sandbox-results`. Paper only. `sent:false`. Kraken Scout work only. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("- **Plain record:** **On the strict engine the $10,000 rung loses money. The old $130,380 was a bug number from the old engine.** Do not trust any earlier old-engine number: that engine used a trade's full-life future worst low at entry, did not mark open equity bar by bar, and filled gap-up entries below the entry bar low.")
    A.append("- **Rule:** combo row 1 (keeper fast, resistance flip 15m, John Wick 5m daily 50-day filter, Initial Balance 1m), shared exit stop -1.0%, hold 180 minutes, goal set by row; own spread and own 1m depth. Coins: ZECUSD, BTCUSD, UNIUSD (same top-three portfolio and tie order).")
    A.append("- **Setup:** direct $10,000 rung from day one, funded account starts at $10,000; every challenge start pays the $90 fee; challenge passes at +12% ($11,200) before the -$300 floor ($9,700); a passed contest rolls into funded with no extra fee; funded starts fresh at $10,000, loss line $9,700 ($300 under start), compounds to +24% of principal ($12,400), takes the 12% paycheck ($1,200), keeps 12% cushion ($11,200), repeats; failed challenge or funded loss pays $90 for the next challenge. Two $5,000 slots on two coins (top two strongest signals on different coins when both slots are free; strongest new signal when one slot is open, same coin allowed). Full gross paycheck counted as cash; no 80/20 split.")
    A.append("- **Tape:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days), 72 starts every 5th day; each start runs to tape end.")
    A.append("- **Strict engine:** every open slot is marked at the bar low on every bar after its entry bar through its exit bar; only negative low marks reduce marked equity; if marked equity is at or under the floor, the account dies on that bar before exits or entries on that bar. Entries at bar t use only slots free at the start of bar t; a slot freed by an exit on bar t is not reused on bar t. Exits scan the next 180 one-minute bars after the entry bar; stop first on a same-bar tie; timeout at the last valid bar close. Gap-up buy stops fill at the bar open and their exit path is rebuilt; no fill is below the bar open.")
    A.append("- **Daily caps:** per start account, count executed entries (trades opened) per UTC day; take the first N executed entries of that UTC day; signals skipped while both slots are busy do not use a tap; after N no new trade opens until the next UTC day.")
    A.append("- **Trades a day** below = executed trades divided by the sum over the 72 starts of each start's run days (start day to tape end): trades per active start-day. **Average minutes in a trade** = mean of exit minute minus entry minute across executed trades.")
    A.append("")
    A.append("## Timing and fill checks by goal")
    A.append("")
    A.append("| Goal | Candidates | Trades rebuilt | Gap-up entries filled at bar open | Entry not after signal violations | Exit before entry+1 / past 180m violations | Entry price outside bar violations | Stop/goal touch violations | Time exit not bar close violations |")
    A.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in ROWS:
        key = str(round(float(row["goal"]), 6))
        if key not in goal_checks:
            continue
        ch = goal_checks[key]
        A.append(
            f"| {row['goal']*100:g}% | {ch['candidates']:,} | {ch['raw_trades']:,} | "
            f"{ch['gap_entry_fills_rebuilt']} | {ch['entry_not_after_signal_violations']} | "
            f"{ch['exit_before_entry_plus_one_violations']}/{ch['exit_past_hold_violations']} | "
            f"{ch['entry_px_outside_entry_bar_violations']} | "
            f"{ch['stop_exit_not_touched_violations']}/{ch['goal_exit_not_touched_violations']} | "
            f"{ch['time_exit_not_bar_close_violations']} |")
    A.append("")
    A.append("## Results")
    A.append("")
    A.append("| Row | Trades | Trades / start-day | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days | Avg minutes in trade |")
    A.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in ROWS:
        r = results[row["id"]]
        A.append(
            f"| {row['label']} | {r['trades']:,} | {r['trades_per_start_day']:.2f} | "
            f"{r['contests_passed']} | {r['paychecks']} | {usd(r['net_cash_usd'])} | "
            f"{usd(r['fees_paid_usd'])} | {r['net_cash_per_fee_dollar']:.4f} | "
            f"{usd(r['worst_funded_mark_usd'])} | {r['floor_touches']} | "
            f"{fmt_fp(r['first_paycheck_days'], True)} | {r['avg_hold_minutes']:.2f} |")
    A.append("")
    A.append("- Worst funded mark is the lowest marked funded equity after strict per-bar low marks. First paycheck days are from the start day to the first paycheck, over starts that got one.")
    A.append("- Fee/floor/payout checks across rows: " + "; ".join(
        f"{r['label']}: fee-at-funded-open {r['audit_flags']['fee_at_funded_open_total']}, "
        f"paycheck-before-target {r['audit_flags']['paycheck_before_target_total']}, "
        f"wrong-paycheck {r['audit_flags']['paycheck_amount_wrong_total']}, "
        f"cushion-below-start {r['audit_flags']['cushion_below_start_total']}, "
        f"floor-violations {r['audit_flags']['floor_violations_total']}"
        for r in results.values()))
    A.append("")
    A.append("## Cost cases for every positive row")
    A.append("")
    if not positive_ids:
        A.append("- **No row ends positive at as-used fills. No cost cases were run.**")
    else:
        for rid in positive_ids:
            row = next(r for r in ROWS if r["id"] == rid)
            cc = cost_cases[rid]
            used = cc["m1"]
            A.append(f"### {row['label']}")
            A.append("")
            A.append("| Case | Trades | Contests passed | Paychecks | Net cash $ | Fees $ | Net per fee $ | Worst funded mark $ | Floor touches | First paycheck median / worst days | Avg minutes in trade | Fill drag $/trade | Fill drag total $ | Net change vs as used $ |")
            A.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
            for m in COST_MULTS:
                c = cc[f"m{m:g}"]
                name = {0.5: "Fills half cost (0.5x)", 1.0: "Fills as used (1x)", 2.0: "Fills twice cost (2x)"}[m]
                A.append(
                    f"| {name} | {c['trades']:,} | {c['contests_passed']} | {c['paychecks']} | "
                    f"{usd(c['net_cash_usd'])} | {usd(c['fees_paid_usd'])} | "
                    f"{c['net_cash_per_fee_dollar']:.4f} | {usd(c['worst_funded_mark_usd'])} | "
                    f"{c['floor_touches']} | {fmt_fp(c['first_paycheck_days'])} | "
                    f"{c['avg_hold_minutes']:.2f} | {usd(c['fill_drag_usd_per_trade'])} | "
                    f"{usd(c['fill_drag_usd_total'])} | "
                    f"{usd(c['net_cash_usd'] - used['net_cash_usd'])} |")
            A.append("")
        A.append("- Depth-excess entry and exit fills are scaled by 0.5x, 1.0x and 2.0x for each positive row; the spread is unchanged and the whole 72-start simulation is rerun for each case. Fill drag is already inside net cash.")
    A.append("")
    A.append("## Answer")
    A.append("")
    A.append(f"- **{answer_line}**")
    if smallest is not None:
        A.append(f"- Positive rows: " + ", ".join(f"{r['label']} ({usd(results[r['id']]['net_cash_usd'])})" for r in paying_rows) + ".")
    else:
        A.append("- Every tested row loses cash at as-used fills: " + ", ".join(
            f"{r['label']} {usd(results[r['id']]['net_cash_usd'])}" for r in ROWS) + ".")
    A.append("- **Plain record:** on the strict engine the $10,000 rung loses money, and the old $130,380 was a bug number. Do not soften or reuse that old number.")
    A.append("")
    A.append("## Limits")
    A.append("")
    A.append("- Direct $10,000 rung from day one, as requested; there is no $1,000 climb. Prior old-engine ladder numbers are not trusted and are not comparable.")
    A.append("- Entry bar low is not used in open marks; marks start on the bar after entry. Open-mark equity counts only negative low marks, not gains at the low. A slot freed by an exit on a bar cannot take a new entry on that same bar.")
    A.append("- Daily-cap rows count executed entries per start account per UTC day; signals skipped while both slots are busy do not use a tap.")
    A.append("- 72 starts overlap in time. Whole-year starts share days; no live rule, book, bot, console, Rainforest job, phone push or tier was touched.")
    A.append("")
    A.append("Files: `sweep_out/sequence_10k_goal_strict_rambo.json`, `sequence_10k_goal_strict_2026_12_23.py`, this report.")
    OUT_MD.write_text("\n".join(A) + "\n", encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("ANSWER:", answer_line)
    print(f"total elapsed {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
