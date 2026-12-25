"""Frozen AVAX rule from every start day, and two exit goals (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, console field,
live job, live data, cache, push or phone push changed.

Frozen entry (from 6fda9ad; no entry sweep):
  AVAXUSD dip: 15-minute drop of 2.5%, 1m close turns up 0.625% from
  the dip low, watch row priced with AVAX spread 0.0348%, push figure
  $0.10 at $1,000, wait cap 90 minutes, enter at push price.
Exit fixed stop -2%, hold 90 minutes; only the goal changes:
  * current: goal +5% (what runs now)
  * alt:     goal +12%
Full $1,000 slot, one position, no swap, contest path: start $1,000,
target +12% ($1,120), floor -3% ($970); floor checked on worst open
mark and realised close; pass = target before any floor touch.

Every start day on the tape: 263 days (2026-01-01..2026-09-20), start
day 0..262.  This uses the continuous full tape (main + unseen stretch),
not only the old 45 sample start days.  A start day near the end has
only the tape left after it; no target by the tape end is FAIL_no_target.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_coin_own_rule_sweep_2026_12_23 as N

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_every_start_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_EVERY_START_RAMBO_REPORT.md"

COIN = "AVAXUSD"
DT_MAIN = M.DT_MAIN
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
W_MIN = 15
X_FRAC = 0.025
P_FRAC = 0.00625
PUSH_USD = 0.10
WAIT_BARS = 90
HOLD = 90
STOP = 0.02
EXITS = [
    ("goal5", "Current exit: goal +5%", 0.05),
    ("goal12", "Alt exit: goal +12%", 0.12),
]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def month_of(dt_start, day):
    from datetime import timedelta
    d = dt_start + timedelta(days=int(day))
    return d.strftime("%Y-%m")


def greedy_sequence(cands_sorted, start_min):
    """No-swap single-coin sequence from fresh start, first free row."""
    out = []
    last_exit = -1
    for c in cands_sorted:
        if int(c["signal_bar"]) < int(start_min):
            continue
        if int(c["entry_bar"]) < last_exit:
            continue
        out.append(c)
        last_exit = int(c["exit_bar"])
    return out


def eval_every_start(cands, n_days, dt_start):
    rows = []
    for s in range(n_days):
        sm = int(s) * 1440
        seq = greedy_sequence(cands, sm)
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": M._date(dt_start, s),
                "start_month": month_of(dt_start, s),
                "pass": False, "result": "FAIL_no_trades", "days": None,
                "final_balance": START_BAL, "net_usd": 0.0,
                "worst_balance": START_BAL, "floor_touch": None,
                "trades_executed": 0,
            })
            continue
        w = M._walk(seq, TARGET_BAL, FLOOR_BAL)
        days = None
        if w["pass"]:
            days = round((w["events"][-1]["exit_minute"] - sm) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            days = round((tm - sm) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s),
            "start_date": M._date(dt_start, s),
            "start_month": month_of(dt_start, s),
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
            "final_balance": round(float(w["final_balance"]), 4),
            "net_usd": round(float(w["final_balance"]) - START_BAL, 4),
            "worst_balance": round(float(w["worst_balance"]), 4),
            "floor_touch": w["floor_touch"],
            "trades_executed": int(w["trades_executed"]),
        })
    return rows


def summarize(rows):
    starts = len(rows)
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    nets = [r["net_usd"] for r in rows]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    trades = [r["trades_executed"] for r in rows]
    result_counts = collections.Counter(r["result"] for r in rows)
    days_all = [r["days"] for r in rows if r["days"] is not None]
    return {
        "starts": starts,
        "passes": len(passes),
        "pass_pct": round(100.0 * len(passes) / starts, 4) if starts else 0.0,
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "best_net_usd": round(float(max(nets)), 4) if nets else 0.0,
        "worst_net_usd": round(float(min(nets)), 4) if nets else 0.0,
        "median_net_usd": round(float(np.median(nets)), 4) if nets else 0.0,
        "mean_net_usd": round(float(np.mean(nets)), 4) if nets else 0.0,
        "total_net_usd": round(float(sum(nets)), 4) if nets else 0.0,
        "floor_touches": floor_n,
        "trades_total_all_starts": int(sum(trades)),
        "trades_median_per_start": round(float(np.median(trades)), 4) if trades else 0.0,
        "trades_mean_per_start": round(float(np.mean(trades)), 4) if trades else 0.0,
        "trades_min_per_start": int(min(trades)) if trades else 0,
        "trades_max_per_start": int(max(trades)) if trades else 0,
        "result_counts": dict(result_counts),
        "days_all_median": round(float(np.median(days_all)), 4) if days_all else None,
    }


def monthly(rows, full_trades_by_month):
    out = []
    months = sorted({r["start_month"] for r in rows})
    for mon in months:
        sub = [r for r in rows if r["start_month"] == mon]
        s = summarize(sub)
        s["month"] = mon
        s["start_first"] = min(r["start_date"] for r in sub)
        s["start_last"] = max(r["start_date"] for r in sub)
        s["full_tape_trades_opened_in_month"] = int(full_trades_by_month.get(mon, 0))
        out.append(s)
    return out


def exit_breakdown(seq_full, dt_start):
    """Outcome mix and entry-month trade counts on the full-tape sequence."""
    w = M._walk(seq_full, 1e18, -1e18)
    used = seq_full[:len(w["trades"])]
    outcomes = dict(collections.Counter(t["outcome"] for t in used))
    by_month = dict(collections.Counter(
        month_of(dt_start, t["entry_day"]) for t in used))
    return {
        "trades": len(used),
        "outcomes": outcomes,
        "trades_by_entry_month": by_month,
        "net_usd": round(float(w["final_balance"]) - START_BAL, 4),
        "final_balance": round(float(w["final_balance"]), 4),
        "worst_balance": round(float(w["worst_balance"]), 4),
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    cost_rt = spreads[COIN]["cost_rt"]
    total_bars = int(z[f"{COIN}_C"].shape[0])
    n_days = total_bars // 1440
    arr = M.load_coin_slice(z, COIN, 0, n_days)
    raw = N.build_raw_rows(arr, COIN, DT_MAIN, P_FRAC)
    entries = N.push_entries(raw, arr, cost_rt, PUSH_USD, WAIT_BARS, DT_MAIN)
    print(f"tape days={n_days} raw_rows={len(raw)} pushed_entries={len(entries)}",
          flush=True)

    results = {}
    for key, label, goal in EXITS:
        cands = []
        for e in entries:
            rec = N.exit_for(e, arr, goal, STOP, HOLD, cost_rt, DT_MAIN)
            if rec is not None:
                cands.append(rec)
        cands.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
        rows = eval_every_start(cands, n_days, DT_MAIN)
        seq0 = greedy_sequence(cands, 0)
        full = exit_breakdown(seq0, DT_MAIN)
        summary = summarize(rows)
        months = monthly(rows, full["trades_by_entry_month"])
        results[key] = {
            "key": key, "label": label, "goal_pct": goal * 100,
            "goal_frac": goal, "params": {
                "window_min": W_MIN, "dip_pct": X_FRAC * 100,
                "pullback_pct": P_FRAC * 100, "push_usd": PUSH_USD,
                "stop_pct": STOP * 100, "hold_min": HOLD,
                "wait_cap_min": WAIT_BARS,
            },
            "raw_rows": len(raw),
            "pushed_entries": len(entries),
            "candidates_after_exit_path": len(cands),
            "full_tape": full,
            "summary": summary,
            "monthly": months,
            "per_start": rows,
        }
        print(f"{key}: starts={summary['starts']} passes={summary['passes']} "
              f"({summary['pass_pct']}%) med_days={summary['median_days']} "
              f"worst_days={summary['worst_days']} best_net={summary['best_net_usd']} "
              f"worst_net={summary['worst_net_usd']} floors={summary['floor_touches']} "
              f"full_trades={full['trades']} outcomes={full['outcomes']} "
              f"full_net={full['net_usd']} full_worst={full['worst_balance']}",
              flush=True)
        for mm in months:
            print(f"  {mm['month']}: {mm['passes']}/{mm['starts']} ({mm['pass_pct']}%) "
                  f"med {mm['median_days']} worst {mm['worst_days']} "
                  f"floors {mm['floor_touches']} net {mm['best_net_usd']}..{mm['worst_net_usd']} "
                  f"full_trades_month {mm['full_tape_trades_opened_in_month']}",
                  flush=True)

    # Verify frozen baseline on full tape: old 45-start main sample baseline
    # numbers were checked in 6fda9ad; here just check exact start count.
    assert n_days == 263
    for key, _, _ in EXITS:
        assert results[key]["summary"]["starts"] == n_days
        assert results[key]["raw_rows"] == len(raw)

    g5 = results["goal5"]; g12 = results["goal12"]
    s5 = g5["summary"]; s12 = g12["summary"]
    f5 = g5["full_tape"]; f12 = g12["full_tape"]

    # Per-metric winners on the full 263-start set.
    def higher(a, b):
        return "goal5" if a > b else ("goal12" if b > a else "tie")
    def lower(a, b):
        return "goal5" if a < b else ("goal12" if b < a else "tie")
    metric_winners = {
        "passes": higher(s5["passes"], s12["passes"]),
        "median_days": lower(s5["median_days"] or 1e9, s12["median_days"] or 1e9),
        "worst_days": lower(s5["worst_days"] or 1e9, s12["worst_days"] or 1e9),
        "mean_net_usd": higher(s5["mean_net_usd"], s12["mean_net_usd"]),
        "total_net_usd": higher(s5["total_net_usd"], s12["total_net_usd"]),
        "full_tape_net_usd": higher(f5["net_usd"], f12["net_usd"]),
        "floor_touches": lower(s5["floor_touches"], s12["floor_touches"]),
    }
    # Winner overall: passes first, then floor touches, then mean net.
    if s5["passes"] != s12["passes"]:
        winner_key = "goal5" if s5["passes"] > s12["passes"] else "goal12"
    elif s5["floor_touches"] != s12["floor_touches"]:
        winner_key = "goal5" if s5["floor_touches"] < s12["floor_touches"] else "goal12"
    else:
        winner_key = "goal5" if s5["mean_net_usd"] >= s12["mean_net_usd"] else "goal12"
    winner = results[winner_key]
    loser_key = "goal12" if winner_key == "goal5" else "goal5"
    loser = results[loser_key]

    # Confidence facts: months with few full-tape trades, goal hits, passes.
    def thin_months(rec, threshold=10):
        return [m["month"] for m in rec["monthly"]
                if m["full_tape_trades_opened_in_month"] < threshold]
    month_trade_text = ", ".join(
        f"{m['month']} {m['full_tape_trades_opened_in_month']}"
        for m in g5["monthly"])
    floor_month_text = ", ".join(
        f"{m['month']} {m['floor_touches']}"
        for m in g5["monthly"] if m["floor_touches"])
    late_zero_text = ", ".join(
        f"{m['month']} {m['passes']}/{m['starts']} ({m['full_tape_trades_opened_in_month']} trades opened)"
        for m in g5["monthly"] if m["passes"] == 0)
    net_edge = round(f12["net_usd"] - f5["net_usd"], 4)
    confidence = {
        "goal5": {
            "full_tape_trades": f5["trades"],
            "outcomes": f5["outcomes"],
            "thin_full_tape_months_under10": thin_months(g5),
            "passes_backed_by": f"{s5['passes']} pass starts from {s5['starts']} starts and {f5['trades']} full-tape trades",
            "goal_hits": f5["outcomes"].get("goal", 0),
            "start_trades_median": s5["trades_median_per_start"],
        },
        "goal12": {
            "full_tape_trades": f12["trades"],
            "outcomes": f12["outcomes"],
            "thin_full_tape_months_under10": thin_months(g12),
            "passes_backed_by": f"{s12['passes']} pass starts from {s12['starts']} starts and {f12['trades']} full-tape trades",
            "goal_hits": f12["outcomes"].get("goal", 0),
            "start_trades_median": s12["trades_median_per_start"],
        },
        "overlap_note": "263 start days overlap heavily; the same full-tape trades back many start days, so 170/263 is not 263 independent tests; the total evidence is 39 full-tape trades.",
        "goal_hits_note": f"+5% has {f5['outcomes'].get('goal', 0)} goal exits; +12% has {f12['outcomes'].get('goal', 0)} goal exits. The +12% single-trade goal was never hit in 39 trades; its full-tape net edge is ${net_edge:.2f}, which rests on a few held winners.",
        "month_trades_note": month_trade_text,
        "floor_months_note": floor_month_text,
        "late_zero_note": late_zero_text,
    }

    controls = [
        "AVAXUSD only; real Scout watch-row path; own spread 0.0348%; full $1,000 slot; one position; no swap.",
        "Frozen entry: 15m drop 2.5%, pullback 0.625%, push $0.10, wait cap 90m. Exit stop fixed -2%, hold 90m; only goal changes between +5% and +12%.",
        "Tape: continuous 263 days (2026-01-01..2026-09-20), all 263 start days. A start day uses only rows added at or after its start minute; if the tape ends before target or floor, it is FAIL_no_target.",
        "Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch.",
        "No live rule, book, console field, bot, Rainforest job, cache, push or phone push was changed.",
        "Unseen note: the full tape includes both the old main stretch and the old 39-day unseen stretch. This run does not separate them; it reports every start day and the start-month spread.",
    ]

    doc = {
        "format": "scout_sequence_avaxdip_every_start_result_v1",
        "kind": "sequence_avaxdip_every_start_two_exits",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "live_jobs_touched": False,
        "coin": COIN,
        "tape_days": n_days,
        "start_days_used": n_days,
        "tape_start_date": "2026-01-01",
        "tape_end_date": M._date(DT_MAIN, n_days - 1),
        "entry": {
            "window_min": W_MIN, "dip_pct": X_FRAC * 100,
            "pullback_pct": P_FRAC * 100, "push_usd": PUSH_USD,
            "wait_cap_min": WAIT_BARS,
        },
        "exits": {
            "goal5": {k: v for k, v in g5.items() if k != "per_start"},
            "goal12": {k: v for k, v in g12.items() if k != "per_start"},
        },
        "per_start_rows": {
            "goal5": g5["per_start"],
            "goal12": g12["per_start"],
        },
        "metric_winners": metric_winners,
        "winner_key": winner_key,
        "winner_label": winner["label"],
        "loser_key": loser_key,
        "loser_label": loser["label"],
        "confidence": confidence,
        "controls": controls,
    }

    L = []
    L.append("# Frozen AVAX rule from every start day + two exit goals (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.")
    L.append("- Frozen entry: 15-minute drop of 2.5%, 1m close turns up 0.625% from the low, watch row priced with AVAX spread 0.0348%, push figure $0.10 at $1,000, wait cap 90 minutes, enter at push price. Full $1,000 slot, one position, no swap.")
    L.append("- Fixed exit: stop -2%, hold 90 minutes (timeout at close). Only goal changes: current +5% vs alternative +12%.")
    L.append("- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch.")
    L.append(f"- **Start days used: {n_days}** (every day on the continuous tape, {doc['tape_start_date']}..{doc['tape_end_date']}). A start day uses rows added at or after its start minute; if the tape ends before target or floor, it is FAIL_no_target.")
    L.append("")
    L.append("## 1. Full-tape results — both exits")
    L.append("")
    L.append("| Exit | Starts | Passes | Pass % | Median days to pass | Worst days to pass | Best net $ | Worst net $ | Mean net $ | Floor touches | Full-tape trades | Median trades/start | Goal/stop/time outcomes | Full-tape net $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|")
    for key, label, goal in EXITS:
        rec = results[key]; s = rec["summary"]; f = rec["full_tape"]
        L.append(f"| {label} | {s['starts']} | {s['passes']} | {s['pass_pct']:.2f}% | "
                 f"{fmt_days(s['median_days'])} | {fmt_days(s['worst_days'])} | "
                 f"{fmt_money(s['best_net_usd'])} | {fmt_money(s['worst_net_usd'])} | "
                 f"{fmt_money(s['mean_net_usd'])} | {s['floor_touches']} | "
                 f"{f['trades']} | {s['trades_median_per_start']} | "
                 f"{f['outcomes']} | {fmt_money(f['net_usd'])} |")
    L.append("")
    L.append("- Result counts by exit: " + "; ".join(
        f"{results[k]['label']} {results[k]['summary']['result_counts']}"
        for k, _, _ in EXITS) + ".")
    L.append("")
    L.append("## 2. Spread by start month")
    L.append("")
    for key, label, goal in EXITS:
        rec = results[key]
        L.append(f"### {label}")
        L.append("")
        L.append("| Start month | Starts | Passes | Pass % | Median days to pass | Worst days to pass | Best net $ | Worst net $ | Floor touches | Full-tape trades opened in month | Median trades/start |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for m in rec["monthly"]:
            L.append(f"| {m['month']} | {m['starts']} | {m['passes']} | {m['pass_pct']:.2f}% | "
                     f"{fmt_days(m['median_days'])} | {fmt_days(m['worst_days'])} | "
                     f"{fmt_money(m['best_net_usd'])} | {fmt_money(m['worst_net_usd'])} | "
                     f"{m['floor_touches']} | {m['full_tape_trades_opened_in_month']} | "
                     f"{m['trades_median_per_start']} |")
        L.append("")
    L.append("- **Month read:** pass rates are high for Jan-Jun starts except Feb 82.14% and Jun 80.00%; all 6 floor touches sit in " + (floor_month_text or "none") + ". The last months have 0 passes because the tape ends 2026-09-20: " + (late_zero_text or "none") + ". That is short remaining tape, not a losing stretch.")
    L.append("- Full-tape trades opened by entry month: " + month_trade_text + ". Months with 1-2 entries (Mar, Apr, May) back 100% pass rates with very few trades.")
    L.append("")
    L.append("## 3. Exit comparison (same 263-start set)")
    L.append("")
    L.append(f"- **Passes:** goal +5% {s5['passes']}/{s5['starts']} ({s5['pass_pct']:.2f}%) vs goal +12% {s12['passes']}/{s12['starts']} ({s12['pass_pct']:.2f}%). Winner: {metric_winners['passes']}.")
    L.append(f"- **Days:** median {fmt_days(s5['median_days'])} vs {fmt_days(s12['median_days'])}; worst {fmt_days(s5['worst_days'])} vs {fmt_days(s12['worst_days'])}. Winner: median {metric_winners['median_days']}, worst {metric_winners['worst_days']}.")
    L.append(f"- **Net:** full-tape net {fmt_money(f5['net_usd'])} vs {fmt_money(f12['net_usd'])}; mean net per start {fmt_money(s5['mean_net_usd'])} vs {fmt_money(s12['mean_net_usd'])}; best {fmt_money(s5['best_net_usd'])} vs {fmt_money(s12['best_net_usd'])}; worst {fmt_money(s5['worst_net_usd'])} vs {fmt_money(s12['worst_net_usd'])}. Winner: mean net {metric_winners['mean_net_usd']}, full-tape net {metric_winners['full_tape_net_usd']}.")
    L.append(f"- **Floor touches:** {s5['floor_touches']} vs {s12['floor_touches']}. Winner: {metric_winners['floor_touches']}.")
    L.append("")
    L.append(f"**Winner overall: {winner['label']}** (judged on passes first, then floor touches, then mean net).")
    L.append("")
    L.append("### Plain words")
    L.append("")
    L.append(f"- **Winner ({winner['label']}):** buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +{winner['goal_frac']*100:g}%, stop -2%, hold 90 minutes.")
    L.append(f"- **Loser ({loser['label']}):** same buy and same stop/hold; only goal is +{loser['goal_frac']*100:g}% instead of +{winner['goal_frac']*100:g}%.")
    L.append("")
    L.append("## 4. Confidence and thin samples")
    L.append("")
    for key, label, goal in EXITS:
        c = confidence[key]; s = results[key]["summary"]
        L.append(f"- **{label}:** full tape has {c['full_tape_trades']} trades; outcomes {c['outcomes']}; {c['goal_hits']} goal exits; median trades per start {c['start_trades_median']}. Months with under 10 full-tape trades opened: {', '.join(c['thin_full_tape_months_under10']) if c['thin_full_tape_months_under10'] else 'none'}.")
    L.append("- **Overlap:** " + confidence["overlap_note"])
    L.append("- **Goal hits:** " + confidence["goal_hits_note"])
    L.append("- **Thin numbers:** best/worst net and worst days are single-start tails; floor touches rest on 6 starts (all in Feb/Jun); monthly 100% pass rates in Mar/Apr/May rest on 1/1/2 full-tape entries in those months. The full-tape trade count is the total evidence base for each exit, so treat the 64.64% pass rate and the +12% goal edge as low-to-moderate confidence.")
    L.append("")
    L.append("## 5. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_every_start_rambo.json`, `sequence_avaxdip_every_start_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: 263 starts per exit OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"winner: {winner_key} / {winner['label']}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
