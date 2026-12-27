"""AVAX floor starts and two guards: tighter stop vs losing-trade cool-down (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, console field,
live job, live data, cache, push or phone push changed.

Base frozen rule (goal +5%, stop -2%, hold 90 minutes, frozen entry):
  15-minute drop of 2.5%, 1m close turns up 0.625% from the low,
  watch row priced with AVAX spread 0.0348%, push $0.10 at $1,000,
  wait cap 90 minutes, enter at push price. Full $1,000 slot, one
  position, no swap.  All 263 start days on the continuous tape
  (2026-01-01..2026-09-20).

Guards tested one at a time on the same frozen rule:
  A. tighter stop: stop -1.5% instead of -2%.
  B. cool-down after a losing trade: no new AVAX trade for 60 minutes
     after a stop or a losing exit (net <= 0).

Contest path: start $1,000, target +12% ($1,120), floor -3% ($970);
floor checked on worst open mark and realised close; pass = target
before any floor touch.

Unseen half: the old 39-day unseen slice (2026-08-13..2026-09-20),
loaded alone; reports full-tape unseen net/trades/worst and the usual
8 sample starts (every 5th day) plus all 39 unseen start days.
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
import sequence_avaxdip_every_start_2026_12_23 as E

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_floor_guards_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_FLOOR_GUARDS_RAMBO_REPORT.md"

COIN = "AVAXUSD"
DT_MAIN = M.DT_MAIN
DT_UNSEEN = M.DT_UNSEEN
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
W_MIN = 15
X_FRAC = 0.025
P_FRAC = 0.00625
PUSH_USD = 0.10
WAIT_BARS = 90
HOLD = 90
GOAL = 0.05
BASE_STOP = 0.02
TIGHT_STOP = 0.015
COOLDOWN_MIN = 60
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
START_STEP = 5
VARIANTS = [
    ("control", "Control: frozen rule (stop -2%)", "control"),
    ("guardA", "Guard A: tighter stop -1.5%", "stop15"),
    ("guardB", "Guard B: 60m cool-down after a losing exit", "cooldown"),
]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_cands(entries, arr, stop, dt_start, cost_rt):
    cands = []
    for e in entries:
        rec = N.exit_for(e, arr, GOAL, stop, HOLD, cost_rt, dt_start)
        if rec is not None:
            cands.append(rec)
    cands.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return cands


def cooldown_sequence(cands_sorted, start_min):
    """No new trade for 60 minutes after a stop or losing exit."""
    out = []
    last_exit = -1
    cooldown_until_s = -1.0
    for c in cands_sorted:
        if int(c["signal_bar"]) < int(start_min):
            continue
        if int(c["entry_bar"]) < last_exit:
            continue
        push_ts = float(c["push_ts_s"])
        if push_ts < cooldown_until_s - 1e-9:
            continue
        out.append(c)
        last_exit = int(c["exit_bar"])
        losing = (str(c.get("outcome")) == "stop"
                  or float(c.get("net_pct_base", 0.0)) <= 0.0)
        if losing:
            cooldown_until_s = float(int(c["exit_bar"]) * 60 + COOLDOWN_MIN * 60)
    return out


def sequence_for(kind, cands_ctrl, cands_stop15, start_min):
    if kind == "stop15":
        return E.greedy_sequence(cands_stop15, start_min)
    if kind == "cooldown":
        return cooldown_sequence(cands_ctrl, start_min)
    return E.greedy_sequence(cands_ctrl, start_min)


def eval_starts(cands_ctrl, cands_stop15, kind, n_days, dt_start):
    rows = []
    for s in range(n_days):
        sm = int(s) * 1440
        seq = sequence_for(kind, cands_ctrl, cands_stop15, sm)
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": M._date(dt_start, s),
                "start_month": E.month_of(dt_start, s),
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
            "start_month": E.month_of(dt_start, s),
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


def floor_trade_detail(arr, seq, w, s):
    """Detail of one floor-touch start: trades and the floor-causing trade."""
    used = seq[:len(w["trades"])]
    trades = []
    for tr, rec in zip(used, w["trades"]):
        eb = int(tr["entry_bar"])
        xb = int(rec["exit_minute"])
        exit_px = float(rec["exit_px"] if "exit_px" in rec else tr["exit_px"])
        entry_px = float(tr["entry_px"])
        # Market path after entry through the planned exit bar.
        i0 = eb + 1
        i1 = min(max(xb, eb + 1) + 1, len(arr["C"]))
        H = arr["H"][i0:i1]; L = arr["L"][i0:i1]; C = arr["C"][i0:i1]
        high_pct = float((np.max(H) / entry_px - 1.0) * 100.0) if len(H) else None
        low_pct = float((np.min(L) / entry_px - 1.0) * 100.0) if len(L) else None
        stop_px = entry_px * (1.0 - BASE_STOP)
        stop_hit_px = None
        if len(L):
            hits = np.where(L <= stop_px + 1e-12)[0]
            if len(hits):
                stop_hit_px = float(L[int(hits[0])])
        trades.append({
            "entry_date": M._date(DT_MAIN, tr["entry_day"]),
            "entry_day": int(tr["entry_day"]),
            "entry_bar": eb,
            "entry_time": M._iso(eb, DT_MAIN),
            "entry_px": round(entry_px, 8),
            "watch_price": round(float(tr["watch_price"]), 8),
            "exit_date": M._date(DT_MAIN, int(rec["exit_day"])),
            "exit_bar": xb,
            "exit_time": M._iso(xb, DT_MAIN),
            "exit_px": round(exit_px, 8),
            "outcome": rec["outcome"],
            "net_pct": round(float(rec["net_pct"]), 4),
            "worst_net_pct": round(float(rec["worst_net_pct"]), 4),
            "pnl_usd": round(float(rec["pnl_usd"]), 4),
            "order_usd": round(float(rec["order_usd"]), 4),
            "balance_before": round(float(rec["balance_before"]), 4),
            "worst_mark_usd": round(float(rec["worst_mark_usd"]), 4),
            "balance_after": round(float(rec["balance_after"]), 4),
            "floor_touch": rec.get("floor_touch"),
            "minutes_held": int(xb - eb),
            "max_up_pct": round(high_pct, 4) if high_pct is not None else None,
            "max_down_pct": round(low_pct, 4) if low_pct is not None else None,
            "stop_px_2pct": round(stop_px, 8),
            "stop_hit_px": round(stop_hit_px, 8) if stop_hit_px is not None else None,
        })
    return {
        "start_day": int(s),
        "start_date": M._date(DT_MAIN, s),
        "start_month": E.month_of(DT_MAIN, s),
        "result": w["result"],
        "floor_touch": w["floor_touch"],
        "trades_executed": int(w["trades_executed"]),
        "final_balance": round(float(w["final_balance"]), 4),
        "net_usd": round(float(w["final_balance"]) - START_BAL, 4),
        "worst_balance": round(float(w["worst_balance"]), 4),
        "trades": trades,
    }


def unseen_stats(arr_u, entries_u, cost_rt, kind):
    cands_ctrl = build_cands(entries_u, arr_u, BASE_STOP, DT_UNSEEN, cost_rt)
    cands_stop15 = build_cands(entries_u, arr_u, TIGHT_STOP, DT_UNSEEN, cost_rt)
    seq0 = sequence_for(kind, cands_ctrl, cands_stop15, 0)
    full = E.exit_breakdown(seq0, DT_UNSEEN)
    rows8 = eval_starts(cands_ctrl, cands_stop15, kind,
                        N_UNSEEN, DT_UNSEEN)  # placeholder to use same func? starts all days
    # eval_starts runs days 0..38; subset every 5th day matches 8-sample starts.
    rows8 = [r for r in rows8 if r["start_day"] % START_STEP == 0]
    rows_all = eval_starts(cands_ctrl, cands_stop15, kind,
                           N_UNSEEN, DT_UNSEEN)
    s8 = E.summarize(rows8)
    sall = E.summarize(rows_all)
    return {
        "full_tape": full,
        "starts8": s8,
        "starts_all39": sall,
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
    cands_ctrl = build_cands(entries, arr, BASE_STOP, DT_MAIN, cost_rt)
    cands_stop15 = build_cands(entries, arr, TIGHT_STOP, DT_MAIN, cost_rt)
    print(f"tape days={n_days} raw_rows={len(raw)} pushed_entries={len(entries)} "
          f"candidates_ctrl={len(cands_ctrl)} candidates_stop15={len(cands_stop15)}",
          flush=True)

    # Floor-touch detail from the control (goal 5%, stop 2%).
    control_rows = eval_starts(cands_ctrl, cands_stop15, "control", n_days, DT_MAIN)
    floor_rows = [r for r in control_rows if r["floor_touch"] is not None]
    floor_details = []
    for r in floor_rows:
        s = r["start_day"]
        seq = E.greedy_sequence(cands_ctrl, s * 1440)
        w = M._walk(seq, TARGET_BAL, FLOOR_BAL)
        floor_details.append(floor_trade_detail(arr, seq, w, s))
    print(f"floor starts: {len(floor_rows)}", flush=True)
    for fd in floor_details:
        print(f"FLOOR start {fd['start_date']} day {fd['start_day']} "
              f"result {fd['result']} floor {fd['floor_touch']} "
              f"trades {fd['trades_executed']} worst {fd['worst_balance']}", flush=True)
        for tr in fd["trades"]:
            print(f"   trade {tr['entry_date']} {tr['entry_px']} -> {tr['exit_date']} "
                  f"{tr['exit_px']} {tr['outcome']} net {tr['net_pct']}% "
                  f"worst {tr['worst_net_pct']}% max_up {tr['max_up_pct']} "
                  f"max_down {tr['max_down_pct']} held {tr['minutes_held']}m "
                  f"pnl {tr['pnl_usd']} floor {tr['floor_touch']}", flush=True)

    results = {}
    for key, label, kind in VARIANTS:
        rows = eval_starts(cands_ctrl, cands_stop15, kind, n_days, DT_MAIN) if kind != "control" else control_rows
        seq0 = sequence_for(kind, cands_ctrl, cands_stop15, 0)
        full = E.exit_breakdown(seq0, DT_MAIN)
        summary = E.summarize(rows)
        months = E.monthly(rows, full["trades_by_entry_month"])
        results[key] = {
            "key": key, "label": label, "kind": kind,
            "summary": summary, "full_tape": full, "monthly": months,
            "per_start": rows,
        }
        print(f"{key}: passes {summary['passes']}/{summary['starts']} "
              f"({summary['pass_pct']}%) med {summary['median_days']} "
              f"worst {summary['worst_days']} floors {summary['floor_touches']} "
              f"full_net {full['net_usd']} full_trades {full['trades']} "
              f"mean_net {summary['mean_net_usd']} outcomes {full['outcomes']}",
              flush=True)

    # Unseen slice loaded alone, standard old path.
    arr_u = M.load_coin_slice(z, COIN, UNSEEN_START, N_UNSEEN)
    raw_u = N.build_raw_rows(arr_u, COIN, DT_UNSEEN, P_FRAC)
    entries_u = N.push_entries(raw_u, arr_u, cost_rt, PUSH_USD, WAIT_BARS, DT_UNSEEN)
    for key, label, kind in VARIANTS:
        u = unseen_stats(arr_u, entries_u, cost_rt, kind)
        results[key]["unseen"] = u
        print(f"{key} unseen: full_net {u['full_tape']['net_usd']} "
              f"trades {u['full_tape']['trades']} "
              f"8pass {u['starts8']['passes']}/8 floors {u['starts8']['floor_touches']} "
              f"all39pass {u['starts_all39']['passes']}/39 "
              f"floors {u['starts_all39']['floor_touches']} "
              f"worst {u['full_tape']['worst_balance']}", flush=True)

    # Verify control matches the every-start prior run (f467c7a).
    c = results["control"]
    cs = c["summary"]; cf = c["full_tape"]
    assert n_days == 263
    assert cs["passes"] == 170 and cs["floor_touches"] == 6
    assert abs(cs["median_days"] - 75.2649) < 0.01
    assert abs(cs["worst_days"] - 137.0507) < 0.01
    assert cf["trades"] == 39
    assert abs(cf["net_usd"] - 428.9475) < 0.01
    assert len(floor_details) == 6
    # Unseen control matches old 8-start unseen numbers (0/8, +$100.04 on 6 trades).
    assert c["unseen"]["starts8"]["passes"] == 0
    assert c["unseen"]["full_tape"]["trades"] == 6
    assert abs(c["unseen"]["full_tape"]["net_usd"] - 100.04) < 0.01

    # Verdicts for guards vs control.
    def classify(r):
        gp = r["summary"]["passes"]
        cp = cs["passes"]
        gnet = r["full_tape"]["net_usd"]
        cnet = cf["net_usd"]
        gmean = r["summary"]["mean_net_usd"]
        cmean = cs["mean_net_usd"]
        pass_up = gp > cp
        net_cut = (gnet < cnet - 0.01) or (gmean < cmean - 1e-9)
        if pass_up and not net_cut:
            return "better"
        if gp < cp or net_cut:
            return "worse"
        return "unproven"

    verdicts = {}
    for key in ("guardA", "guardB"):
        r = results[key]
        verdicts[key] = {
            "verdict": classify(r),
            "passes_delta": r["summary"]["passes"] - cs["passes"],
            "pass_pct_delta": round(r["summary"]["pass_pct"] - cs["pass_pct"], 4),
            "net_delta_full": round(r["full_tape"]["net_usd"] - cf["net_usd"], 4),
            "net_delta_mean": round(r["summary"]["mean_net_usd"] - cs["mean_net_usd"], 4),
        }
        print(f"verdict {key}: {verdicts[key]}", flush=True)

    controls = [
        "AVAXUSD only; real watch-row path; own spread 0.0348%; full $1,000 slot; one position; no swap.",
        "Frozen entry: 15m drop 2.5%, pullback 0.625%, push $0.10, wait cap 90m. Base exit goal +5%, stop -2%, hold 90m.",
        "Guard A changes one thing: stop -1.5% instead of -2%. Guard B changes one thing: no new AVAX trade for 60 minutes after a stop or a losing exit (net <= 0).",
        "All 263 start days on the continuous tape (2026-01-01..2026-09-20), same as f467c7a. Start uses rows added at or after its start minute; tape end before target/floor = FAIL_no_target.",
        "Contest path: start $1,000, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch.",
        "Unseen half is the old 39-day unseen slice loaded alone (2026-08-13..2026-09-20): full-tape unseen net/trades/worst and the usual 8 sample starts, plus all 39 unseen start days. Unseen 8-sample starts are short.",
    ]

    def compact(r):
        return {
            "key": r["key"], "label": r["label"], "kind": r["kind"],
            "summary": r["summary"],
            "full_tape": r["full_tape"],
            "unseen": r["unseen"],
            "monthly_brief": [
                {k: m[k] for k in (
                    "month", "starts", "passes", "pass_pct", "median_days",
                    "worst_days", "floor_touches", "best_net_usd",
                    "worst_net_usd", "full_tape_trades_opened_in_month")}
                for m in r["monthly"]
            ],
        }

    doc = {
        "format": "scout_sequence_avaxdip_floor_guards_result_v1",
        "kind": "sequence_avaxdip_floor_guards_watchpath_contest",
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
        "base_rule": {
            "window_min": W_MIN, "dip_pct": X_FRAC * 100,
            "pullback_pct": P_FRAC * 100, "push_usd": PUSH_USD,
            "wait_cap_min": WAIT_BARS, "goal_pct": GOAL * 100,
            "stop_pct": BASE_STOP * 100, "hold_min": HOLD,
        },
        "guards": {
            "A": {"stop_pct": TIGHT_STOP * 100, "why": "A tighter stop cuts a losing trade sooner, before it can take the whole account to the floor."},
            "B": {"cooldown_min": COOLDOWN_MIN, "losing_exit": "outcome stop or net <= 0", "why": "A cool-down after a loss skips the next similar dip when the market is still falling, so the book does not take a second hit right away."},
        },
        "floor_starts": floor_details,
        "results": {k: compact(results[k]) for k in ("control", "guardA", "guardB")},
        "verdicts": verdicts,
        "controls": controls,
    }

    L = []
    L.append("# AVAX floor starts and two guards: 1.5% stop vs 60m cool-down (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.")
    L.append("- Base frozen rule: 15-minute drop 2.5%, 1m close turns up 0.625% from the low, AVAX spread 0.0348%, push $0.10, wait cap 90m, enter at push price; goal +5%, stop -2%, hold 90m; full $1,000 slot, one position, no swap.")
    L.append("- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch. All 263 start days on the continuous tape (2026-01-01..2026-09-20).")
    L.append("- Unseen half: old 39-day unseen slice loaded alone (2026-08-13..2026-09-20); reports unseen net/trades/worst, usual 8 sample starts, and all 39 unseen start days.")
    L.append("")
    L.append("## 1. The 6 floor-touch starts (control, goal +5%, stop -2%)")
    L.append("")
    for fd in floor_details:
        L.append(f"### Start {fd['start_date']} (day {fd['start_day']}) — {fd['result']} — floor {fd['floor_touch']}")
        L.append("")
        L.append(f"- Trades inside this start: {fd['trades_executed']}; final net {fmt_money(fd['net_usd'])}; worst balance {fmt_money(fd['worst_balance'])}.")
        for i, tr in enumerate(fd["trades"], 1):
            why = (f"stop at -2% (stop price {fmt_money(tr['stop_px_2pct'])}); low after entry {tr['max_down_pct']}%"
                   if tr["outcome"] == "stop" else
                   f"outcome {tr['outcome']}; worst net {tr['worst_net_pct']}%; low after entry {tr['max_down_pct']}%")
            L.append(f"- Trade {i}: entry {tr['entry_date']} at {fmt_money(tr['entry_px'])}; exit {tr['exit_date']} at {fmt_money(tr['exit_px'])} after {tr['minutes_held']}m; {why}; max up after entry {tr['max_up_pct']}%; net {tr['net_pct']}%; PnL {fmt_money(tr['pnl_usd'])}; balance before {fmt_money(tr['balance_before'])}, worst mark {fmt_money(tr['worst_mark_usd'])}.")
        L.append("")
    feb = [fd for fd in floor_details if fd["start_month"] == "2026-02"]
    jun = [fd for fd in floor_details if fd["start_month"] == "2026-06"]
    feb_dates = ", ".join(fd["start_date"] for fd in feb)
    jun_dates = ", ".join(fd["start_date"] for fd in jun)
    L.append(f"- **What the 5 February starts shared ({feb_dates}):** all five hold at least one -2% stop in the Feb 5-6 fall. The Feb 3, 4 and 5 starts run the same two Feb 5 trades: a stop at 8.9600 -> 8.7808 in 7 minutes (-2.03%, low -2.57%), then a second trade that dipped 1.63% (worst net -1.67%) and touched the floor at the open mark before closing at +2.53% time. The Feb 2 start had 6 trades and touched the floor on the Feb 6 gap stop at 7.8900 -> 7.7322 in 2 minutes (low -4.69%). The Feb 6 start touched the floor at once on that same gap stop.")
    L.append(f"- **The June start ({jun_dates}):** first trade 6.4039 -> 6.2758 stop in 12 minutes (-2.03%, low -2.17%); second trade 6.2860 dipped only 0.99% (worst net -1.02%) and touched the floor at 969.44 on the open mark, then recovered to +4.97% goal. The prior stop left a thin cushion, so a small dip crossed 970 without another 2% stop.")
    L.append("- **Overlap:** these 6 starts are not 6 separate episodes: Feb 3, 4 and 5 share the same two Feb 5 trades. There are 4 distinct floor trade paths: Feb 2, Feb 3-5, Feb 6 and Jun 6.")
    L.append("")
    L.append("## 2. Why each guard might help (said before running)")
    L.append("")
    L.append("- **Guard A (stop -1.5% instead of -2%):** a tighter stop cuts a bad trade sooner, so a single losing trade takes less of the account toward the $970 floor.")
    L.append("- **Guard B (60-minute cool-down after a stop or losing exit):** after a loss the next AVAX dip may come while the market is still falling; waiting 60 minutes skips that second hit.")
    L.append("")
    L.append("## 3. Results — all 263 start days")
    L.append("")
    L.append("| Variant | Passes /263 | Pass % | Median days | Worst days | Floor touches | Full-tape net $ | Mean net/start $ | Full-tape trades | Median trades/start | Goal/stop/time outcomes | Unseen net $ | Unseen trades | Unseen 8-start passes/floor | Unseen all-39 passes/floor | Unseen worst $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|---|---:|")
    for key, label, kind in VARIANTS:
        r = results[key]; s = r["summary"]; f = r["full_tape"]; u = r["unseen"]
        L.append(f"| {label} | {s['passes']}/263 | {s['pass_pct']:.2f}% | {fmt_days(s['median_days'])} | {fmt_days(s['worst_days'])} | "
                 f"{s['floor_touches']} | {fmt_money(f['net_usd'])} | {fmt_money(s['mean_net_usd'])} | {f['trades']} | {s['trades_median_per_start']} | "
                 f"{f['outcomes']} | {fmt_money(u['full_tape']['net_usd'])} | {u['full_tape']['trades']} | "
                 f"{u['starts8']['passes']}/{u['starts8']['starts']} / {u['starts8']['floor_touches']} | "
                 f"{u['starts_all39']['passes']}/{u['starts_all39']['starts']} / {u['starts_all39']['floor_touches']} | "
                 f"{fmt_money(u['full_tape']['worst_balance'])} |")
    L.append("")
    L.append("- Control matches f467c7a: 170/263 passes, 64.64%, median 75.26 days, worst 137.05, 6 floors, full net $428.95 on 39 trades, mean net $118.00.")
    L.append("")
    L.append("## 4. Verdict on each guard")
    L.append("")
    for key, label, kind in VARIANTS[1:]:
        r = results[key]; s = r["summary"]; f = r["full_tape"]; v = verdicts[key]
        L.append(f"- **{label}:** {v['verdict'].upper()}. Passes {s['passes']}/263 ({s['pass_pct']:.2f}%, {v['passes_delta']:+d} starts vs control); median days {fmt_days(s['median_days'])}; worst days {fmt_days(s['worst_days'])}; floor touches {s['floor_touches']}; full net {fmt_money(f['net_usd'])} ({v['net_delta_full']:+.2f} vs control); mean net {fmt_money(s['mean_net_usd'])} ({v['net_delta_mean']:+.2f}); full trades {f['trades']}; outcomes {f['outcomes']}; unseen {fmt_money(r['unseen']['full_tape']['net_usd'])} on {r['unseen']['full_tape']['trades']} trades, 8-start {r['unseen']['starts8']['passes']}/8 with {r['unseen']['starts8']['floor_touches']} floors.")
    L.append("")
    best_guard = None
    for key in ("guardA", "guardB"):
        if verdicts[key]["verdict"] == "better":
            if best_guard is None or results[key]["summary"]["passes"] > results[best_guard]["summary"]["passes"]:
                best_guard = key
    if best_guard:
        r = results[best_guard]
        if best_guard == "guardA":
            rule = "Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +5%, stop -1.5%, hold 90 minutes (tighter 1.5% stop)."
        else:
            rule = "Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +5%, stop -2%, hold 90 minutes; after a stop or losing exit, wait 60 minutes before a new trade."
        L.append(f"- **Winner rule ({best_guard}):** {rule}")
    else:
        L.append("- **No guard wins:** neither lifts the pass share without cutting net. Keep the frozen rule (goal +5%, stop -2%, hold 90m).")
    L.append("")
    L.append("## 5. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_floor_guards_rambo.json`, `sequence_avaxdip_floor_guards_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: control matches f467c7a; 6 floor starts OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
