"""AVAX cushion guard and half-slot reference with goal +12% (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, console field,
live job, live data, cache, push or phone push changed.

Current rule from this message: frozen AVAX buy, goal +12%, stop -2%,
hold 90 minutes.  Old goal +5% is kept in the table as the old record
only and is not retested here.

Variants on the same 263 start days (continuous tape 2026-01-01..2026-09-20):
  1. Control: full $1,000 slot at all times, goal +12%, stop -2%, hold 90m.
  2. Cushion guard: full $1,000 slot while balance > $990; when balance
     is $990 or below, use half the slot ($500) on that trade.
  3. Half slot: $500 slot at all times, reference only.

Why $990 (said before running):
The floor is $970. A full $1,000 trade with a 2% stop plus spread loses
about $20.35 (2.0349%). $990 is the round line about one full stop loss
above the floor: at or below $990, one more full-size stop can take the
account to the floor, so cut the slot to half ($500). Above $990, keep
the full $1,000 slot.

Unseen half: old 39-day unseen slice loaded alone (2026-08-13..2026-09-20);
reports unseen full-tape net/trades/worst, usual 8 sample starts and all
39 unseen start days.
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
import sequence_avaxdip_contest_2026_12_21 as C

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_cushion_guard_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_CUSHION_GUARD_RAMBO_REPORT.md"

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
GOAL_12 = 0.12
STOP = 0.02
CUSHION_LINE = 990.0
FULL_SLOT = 1000.0
HALF_SLOT = 500.0
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
START_STEP = 5
VARIANTS = [
    ("control", "Control: full $1,000 slot always", "control"),
    ("cushion", "Cushion guard: half slot at $990 or below", "cushion"),
    ("half", "Half slot always ($500) - reference", "half"),
]


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_cands(entries, arr, dt_start, cost_rt):
    cands = []
    for e in entries:
        rec = N.exit_for(e, arr, GOAL_12, STOP, HOLD, cost_rt, dt_start)
        if rec is not None:
            cands.append(rec)
    cands.sort(key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return cands


def order_for(mode, balance):
    if mode == "control":
        return FULL_SLOT
    if mode == "half":
        return HALF_SLOT
    return FULL_SLOT if balance > CUSHION_LINE + 1e-9 else HALF_SLOT


def walk_sized(seq, mode, start=START_BAL, target=TARGET_BAL, floor=FLOOR_BAL):
    """Contest walk with the requested slot size rule (no depth)."""
    balance = float(start)
    worst_bal = float(start)
    trades = []
    events = []
    floor_touch = None
    passed = False
    pass_minute = None
    for t in seq:
        order = order_for(mode, balance)
        if order <= 1e-6:
            continue
        net, worst_net, drag = C.trade_net(t, order, False)
        pnl = order * net / 100.0
        wmark = balance + order * min(0.0, worst_net / 100.0)
        new_bal = balance + pnl
        worst_bal = min(worst_bal, wmark, new_bal)
        rec = {
            "entry_day": t["entry_day"],
            "entry_date": M._date(DT_MAIN, t["entry_day"]),
            "entry_minute": int(t["entry_minute"]),
            "entry_hour_utc": t.get("entry_hour_utc"),
            "exit_day": t["exit_day"],
            "exit_minute": int(t["exit_minute"]),
            "outcome": t["outcome"],
            "order_usd": round(order, 4),
            "net_pct": round(net, 6),
            "worst_net_pct": round(worst_net, 6),
            "pnl_usd": round(pnl, 4),
            "balance_before": round(balance, 4),
            "worst_mark_usd": round(wmark, 4),
            "balance_after": round(new_bal, 4),
        }
        if wmark <= floor + 1e-9:
            floor_touch = {
                "at": "open_mark",
                "entry_day": t["entry_day"],
                "entry_minute": int(t["entry_minute"]),
                "worst_mark_usd": round(wmark, 4),
                "balance_before": round(balance, 4),
            }
            rec["floor_touch"] = "open_mark"
            rec["balance_after"] = round(balance, 4)
            trades.append(rec)
            events.append({"kind": "floor", **floor_touch})
            break
        balance = new_bal
        trades.append(rec)
        if balance <= floor + 1e-9:
            floor_touch = {
                "at": "close",
                "entry_day": t["entry_day"],
                "entry_minute": int(t["entry_minute"]),
                "exit_minute": int(t["exit_minute"]),
                "balance_after": round(balance, 4),
            }
            rec["floor_touch"] = "close"
            events.append({"kind": "floor", **floor_touch})
            break
        if balance >= target - 1e-9:
            passed = True
            pass_minute = int(t["exit_minute"])
            events.append({"kind": "target", "exit_day": t["exit_day"],
                           "exit_minute": pass_minute,
                           "balance_after": round(balance, 4)})
            break
    days = None
    if passed:
        days = pass_minute / 1440.0
    elif floor_touch:
        tm = (floor_touch["exit_minute"] if floor_touch.get("at") == "close"
              else floor_touch["entry_minute"])
        days = tm / 1440.0
    return {
        "pass": bool(passed),
        "result": ("PASS" if passed else
                   ("FAIL_floor" if floor_touch else "FAIL_no_target")),
        "days": round(days, 4) if days is not None else None,
        "final_balance": round(balance, 4),
        "worst_balance": round(worst_bal, 4),
        "trades_executed": len(trades),
        "floor_touch": floor_touch,
        "events": events,
        "trades": trades,
    }


def eval_starts(cands, mode, n_days, dt_start):
    rows = []
    for s in range(n_days):
        sm = int(s) * 1440
        seq = E.greedy_sequence(cands, sm)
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
        w = walk_sized(seq, mode, START_BAL, TARGET_BAL, FLOOR_BAL)
        days = None
        if w["pass"] and w["events"]:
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


def full_stats(seq, mode):
    w = walk_sized(seq, mode, START_BAL, 1e18, -1e18)
    trades = w["trades"]
    outcomes = dict(collections.Counter(t["outcome"] for t in trades))
    orders = collections.Counter(
        "full" if abs(t["order_usd"] - FULL_SLOT) < 0.01 else "half"
        for t in trades)
    by_month = dict(collections.Counter(
        E.month_of(DT_MAIN, t["entry_day"]) for t in trades))
    return {
        "trades": len(trades),
        "outcomes": outcomes,
        "order_counts": dict(orders),
        "trades_by_entry_month": by_month,
        "net_usd": round(float(w["final_balance"]) - START_BAL, 4),
        "final_balance": round(float(w["final_balance"]), 4),
        "worst_balance": round(float(w["worst_balance"]), 4),
    }


def unseen_stats(arr_u, entries_u, cost_rt, mode):
    cands = build_cands(entries_u, arr_u, DT_UNSEEN, cost_rt)
    seq0 = E.greedy_sequence(cands, 0)
    wfull = walk_sized(seq0, mode, START_BAL, 1e18, -1e18)
    full = {
        "trades": len(wfull["trades"]),
        "outcomes": dict(collections.Counter(t["outcome"] for t in wfull["trades"])),
        "net_usd": round(float(wfull["final_balance"]) - START_BAL, 4),
        "final_balance": round(float(wfull["final_balance"]), 4),
        "worst_balance": round(float(wfull["worst_balance"]), 4),
    }
    rows_all = eval_starts(cands, mode, N_UNSEEN, DT_UNSEEN)
    rows8 = [r for r in rows_all if r["start_day"] % START_STEP == 0]
    return {
        "full_tape": full,
        "starts8": E.summarize(rows8),
        "starts_all39": E.summarize(rows_all),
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
    cands = build_cands(entries, arr, DT_MAIN, cost_rt)
    print(f"tape days={n_days} raw_rows={len(raw)} entries={len(entries)} cands={len(cands)}",
          flush=True)

    results = {}
    for key, label, mode in VARIANTS:
        rows = eval_starts(cands, mode, n_days, DT_MAIN)
        seq0 = E.greedy_sequence(cands, 0)
        full = full_stats(seq0, mode)
        summary = E.summarize(rows)
        results[key] = {
            "key": key, "label": label, "mode": mode,
            "summary": summary, "full_tape": full, "per_start": rows,
        }
        print(f"{key}: passes {summary['passes']}/263 ({summary['pass_pct']}%) "
              f"med {summary['median_days']} worst {summary['worst_days']} "
              f"floors {summary['floor_touches']} full_net {full['net_usd']} "
              f"mean {summary['mean_net_usd']} trades {full['trades']} "
              f"orders {full['order_counts']} outcomes {full['outcomes']}",
              flush=True)

    # Unseen half loaded alone.
    arr_u = M.load_coin_slice(z, COIN, UNSEEN_START, N_UNSEEN)
    raw_u = N.build_raw_rows(arr_u, COIN, DT_UNSEEN, P_FRAC)
    entries_u = N.push_entries(raw_u, arr_u, cost_rt, PUSH_USD, WAIT_BARS, DT_UNSEEN)
    for key, label, mode in VARIANTS:
        u = unseen_stats(arr_u, entries_u, cost_rt, mode)
        results[key]["unseen"] = u
        print(f"{key} unseen: net {u['full_tape']['net_usd']} trades {u['full_tape']['trades']} "
              f"8pass {u['starts8']['passes']}/8 floor {u['starts8']['floor_touches']} "
              f"all39 {u['starts_all39']['passes']}/39 floor {u['starts_all39']['floor_touches']} "
              f"worst {u['full_tape']['worst_balance']}", flush=True)

    # Verify control goal +12% matches f467c7a (same rule, no sizing guard).
    cs = results["control"]["summary"]; cf = results["control"]["full_tape"]
    assert n_days == 263
    assert cs["passes"] == 170 and cs["floor_touches"] == 6
    assert abs(cs["median_days"] - 55.7542) < 0.01
    assert abs(cs["worst_days"] - 123.15) < 0.01
    assert cf["trades"] == 39
    assert abs(cf["net_usd"] - 445.9266) < 0.01
    assert cf["order_counts"] == {"full": 39}

    # Old goal +5% record from prior runs; not retested here.
    old_record = {
        "label": "Old record: goal +5% control (not rerun)",
        "goal_pct": 5.0, "slot": "full $1,000",
        "summary": {
            "passes": 170, "starts": 263, "pass_pct": 64.6388,
            "median_days": 75.2649, "worst_days": 137.0507,
            "floor_touches": 6, "net_usd_full": 428.9475,
            "mean_net_usd": 117.9985, "trades": 39,
        },
        "unseen": {
            "net_usd": 100.04, "trades": 6,
            "starts8_passes": 0, "starts8_starts": 8, "starts8_floors": 0,
            "starts_all39_passes": 0, "starts_all39_starts": 39,
            "starts_all39_floors": 0, "worst_balance": 992.7657,
        },
        "source": "f467c7a / 876d76c",
    }

    # Cushion verdict vs control.
    cr = results["cushion"]; csu = cr["summary"]; cfu = cr["full_tape"]
    ctrl_s = cs; ctrl_f = cf

    def classify(r):
        s = r["summary"]; f = r["full_tape"]
        pass_up = s["passes"] > ctrl_s["passes"]
        floors_down = s["floor_touches"] < ctrl_s["floor_touches"]
        full_net_ok = f["net_usd"] >= ctrl_f["net_usd"] - 0.01
        mean_net_ok = s["mean_net_usd"] >= ctrl_s["mean_net_usd"] - 1e-9
        net_ok = full_net_ok and mean_net_ok
        if (pass_up or floors_down) and net_ok:
            return "better"
        if (pass_up or floors_down) and not net_ok:
            if s["passes"] < ctrl_s["passes"] and f["net_usd"] < ctrl_f["net_usd"]:
                return "worse"
            return "unproven"
        if s["passes"] < ctrl_s["passes"] or s["floor_touches"] > ctrl_s["floor_touches"] or f["net_usd"] < ctrl_f["net_usd"]:
            return "worse"
        return "unproven"

    cushion_verdict = classify(cr)
    changed_starts = []
    for rc, rg in zip(results["control"]["per_start"], results["cushion"]["per_start"]):
        if (rc["pass"], rc["result"], rc["floor_touch"] is not None,
                rc["trades_executed"], rc["net_usd"]) != (
                rg["pass"], rg["result"], rg["floor_touch"] is not None,
                rg["trades_executed"], rg["net_usd"]):
            changed_starts.append({
                "start_day": rc["start_day"], "start_date": rc["start_date"],
                "control": {"pass": rc["pass"], "result": rc["result"],
                            "floor": rc["floor_touch"] is not None,
                            "trades": rc["trades_executed"], "net_usd": rc["net_usd"],
                            "worst_balance": rc["worst_balance"]},
                "cushion": {"pass": rg["pass"], "result": rg["result"],
                            "floor": rg["floor_touch"] is not None,
                            "trades": rg["trades_executed"], "net_usd": rg["net_usd"],
                            "worst_balance": rg["worst_balance"]},
            })
    verdicts = {
        "cushion": {
            "verdict": cushion_verdict,
            "passes_delta": csu["passes"] - ctrl_s["passes"],
            "pass_pct_delta": round(csu["pass_pct"] - ctrl_s["pass_pct"], 4),
            "floor_delta": csu["floor_touches"] - ctrl_s["floor_touches"],
            "full_net_delta": round(cfu["net_usd"] - ctrl_f["net_usd"], 4),
            "mean_net_delta": round(csu["mean_net_usd"] - ctrl_s["mean_net_usd"], 4),
            "changed_starts_count": len(changed_starts),
        },
    }
    print(f"cushion verdict: {verdicts['cushion']}", flush=True)
    print(f"changed starts: {changed_starts}", flush=True)

    controls = [
        "AVAXUSD only; real watch-row path; own spread 0.0348%; one position; no swap. Current rule: frozen entry, goal +12%, stop -2%, hold 90m.",
        "Frozen entry: 15m drop 2.5%, pullback 0.625%, push $0.10, wait cap 90m. All 263 start days on the continuous tape (2026-01-01..2026-09-20).",
        "Cushion guard: full $1,000 slot while balance > $990; half slot ($500) when balance is $990 or below. Half-slot reference: $500 at all times. Control: full $1,000 at all times.",
        "Why $990: floor is $970; a full $1,000 stop at -2% plus spread loses about $20.35, so $990 is the round line about one full stop loss above the floor.",
        "Contest path: start $1,000, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Tape end before target/floor = FAIL_no_target.",
        "Old goal +5% row is prior record only (f467c7a / 876d76c), not rerun. Unseen half is the old 39-day slice loaded alone: full-tape unseen net/trades/worst, 8 sample starts and all 39 unseen start days.",
    ]

    def compact(r):
        return {
            "key": r["key"], "label": r["label"], "mode": r["mode"],
            "summary": r["summary"], "full_tape": r["full_tape"],
            "unseen": r["unseen"],
        }

    doc = {
        "format": "scout_sequence_avaxdip_cushion_guard_result_v1",
        "kind": "sequence_avaxdip_cushion_guard_watchpath_contest",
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
        "rule": {
            "window_min": W_MIN, "dip_pct": X_FRAC * 100,
            "pullback_pct": P_FRAC * 100, "push_usd": PUSH_USD,
            "wait_cap_min": WAIT_BARS, "goal_pct": GOAL_12 * 100,
            "stop_pct": STOP * 100, "hold_min": HOLD,
        },
        "cushion": {
            "line_balance_usd": CUSHION_LINE,
            "slot_above_line_usd": FULL_SLOT,
            "slot_at_or_below_line_usd": HALF_SLOT,
            "why": "Floor is $970; a full $1,000 stop at -2% plus spread loses about $20.35, so $990 is the round line about one full stop loss above the floor.",
        },
        "old_goal5_record": old_record,
        "results": {k: compact(results[k]) for k in ("control", "cushion", "half")},
        "cushion_changed_starts": changed_starts,
        "verdicts": verdicts,
        "controls": controls,
    }

    L = []
    L.append("# AVAX cushion guard and half-slot reference with goal +12% (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.")
    L.append("- Current rule: frozen AVAX buy (15m drop 2.5%, 0.625% turn up, $0.10 push), goal +12%, stop -2%, hold 90m, full $1,000 slot baseline. One position, no swap.")
    L.append("- Contest path: start $1,000, target +12% ($1,120), floor -3% ($970); floor checked on worst open mark and realised close; pass = target before any floor touch. All 263 start days on the continuous tape (2026-01-01..2026-09-20).")
    L.append("- Old goal +5% is in the table only as the old record, not retested here. Unseen half is the old 39-day unseen slice loaded alone (2026-08-13..2026-09-20), with full-tape unseen net/trades/worst, 8 sample starts and all 39 unseen start days.")
    L.append("")
    L.append("## 1. Why $990 (said before running)")
    L.append("")
    L.append("- The floor is $970. A full $1,000 trade with a 2% stop plus spread loses about $20.35 (2.0349%). $990 is the round line about one full stop loss above the floor: at or below $990, one more full-size stop can take the account to the floor, so cut the slot to half ($500). Above $990, keep the full $1,000 slot.")
    L.append("")
    L.append("## 2. Results — all 263 start days")
    L.append("")
    L.append("| Version | Goal | Slot rule | Passes /263 | Pass % | Median days | Worst days | Floor touches | Full net $ | Mean net $ | Trades | Unseen net $ | Unseen trades | Unseen 8-start passes/floor | Unseen all-39 passes/floor | Unseen worst $ |")
    L.append("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---:|")
    orow = old_record
    L.append(f"| {orow['label']} | 5% | {orow['slot']} | {orow['summary']['passes']}/263 | {orow['summary']['pass_pct']:.2f}% | "
             f"{fmt_days(orow['summary']['median_days'])} | {fmt_days(orow['summary']['worst_days'])} | {orow['summary']['floor_touches']} | "
             f"{fmt_money(orow['summary']['net_usd_full'])} | {fmt_money(orow['summary']['mean_net_usd'])} | {orow['summary']['trades']} | "
             f"{fmt_money(orow['unseen']['net_usd'])} | {orow['unseen']['trades']} | "
             f"{orow['unseen']['starts8_passes']}/{orow['unseen']['starts8_starts']} / {orow['unseen']['starts8_floors']} | "
             f"{orow['unseen']['starts_all39_passes']}/{orow['unseen']['starts_all39_starts']} / {orow['unseen']['starts_all39_floors']} | "
             f"{fmt_money(orow['unseen']['worst_balance'])} |")
    for key, label, mode in VARIANTS:
        r = results[key]; s = r["summary"]; f = r["full_tape"]; u = r["unseen"]
        if key == "control":
            slot_rule = "full $1,000 always"
        elif key == "cushion":
            slot_rule = "$1,000 above $990; $500 at $990 or below"
        else:
            slot_rule = "$500 always"
        L.append(f"| {label} | 12% | {slot_rule} | {s['passes']}/263 | {s['pass_pct']:.2f}% | "
                 f"{fmt_days(s['median_days'])} | {fmt_days(s['worst_days'])} | {s['floor_touches']} | "
                 f"{fmt_money(f['net_usd'])} | {fmt_money(s['mean_net_usd'])} | {f['trades']} | "
                 f"{fmt_money(u['full_tape']['net_usd'])} | {u['full_tape']['trades']} | "
                 f"{u['starts8']['passes']}/{u['starts8']['starts']} / {u['starts8']['floor_touches']} | "
                 f"{u['starts_all39']['passes']}/{u['starts_all39']['starts']} / {u['starts_all39']['floor_touches']} | "
                 f"{fmt_money(u['full_tape']['worst_balance'])} |")
    L.append("")
    L.append("- Control matches f467c7a goal +12%: 170/263 (64.64%), median 55.75 days, worst 123.15, 6 floors, full net $445.93 on 39 trades, mean net $119.52; unseen +$100.04 on 6 trades, 0/8, all-39 0/39.")
    L.append("- Half-slot reference is for comparison only; it is not a proposed guard.")
    L.append("")
    L.append("## 3. Verdict")
    L.append("")
    v = verdicts["cushion"]
    L.append(f"**Cushion guard: {v['verdict'].upper()}.**")
    L.append("")
    L.append(f"- Passes {csu['passes']}/263 ({csu['pass_pct']:.2f}%, {v['passes_delta']:+d} starts vs control); median {fmt_days(csu['median_days'])} days; worst {fmt_days(csu['worst_days'])}; floor touches {csu['floor_touches']} ({v['floor_delta']:+d}); full net {fmt_money(cfu['net_usd'])} ({v['full_net_delta']:+.2f}); mean net {fmt_money(csu['mean_net_usd'])} ({v['mean_net_delta']:+.2f}); trades {cfu['trades']}.")
    L.append(f"- Slot use on full tape: {cfu['order_counts']} trades by size; outcomes {cfu['outcomes']}.")
    L.append(f"- Unseen: {fmt_money(cr['unseen']['full_tape']['net_usd'])} on {cr['unseen']['full_tape']['trades']} trades, 8-start {cr['unseen']['starts8']['passes']}/8 with {cr['unseen']['starts8']['floor_touches']} floors, all-39 {cr['unseen']['starts_all39']['passes']}/39 with {cr['unseen']['starts_all39']['floor_touches']} floors, worst {fmt_money(cr['unseen']['full_tape']['worst_balance'])}.")
    L.append(f"- **Confidence:** the full-tape start-0 path used {cfu['order_counts']} trades by size, so the full-tape net/trades/outcomes are identical to control; the change comes from {len(changed_starts)} start path(s) after an earlier loss (see changed starts below). The +1 start / -1 floor edge is small and low-confidence, and the pass share is still only {csu['pass_pct']:.2f}% (far from 75%).")
    if changed_starts:
        L.append("- Changed starts control -> cushion:")
        for c in changed_starts:
            L.append(f"  - {c['start_date']} (day {c['start_day']}): control {c['control']} -> cushion {c['cushion']}")
    if cushion_verdict == "better":
        L.append("- **Cushion rule:** Buy AVAXUSD after a 15-minute drop of 2.5% when the 1m close turns up 0.625% from the low, then the watch row reaches a $0.10 profit; goal +12%, stop -2%, hold 90 minutes. Use half the $1,000 slot when the balance is $990 or below; use the full $1,000 slot above $990.")
    else:
        L.append("- No cushion rule adopted: the guard does not meet the better test. Keep the current full-slot goal +12% rule unless Anthony orders a change.")
    L.append("")
    L.append("## 4. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_cushion_guard_rambo.json`, `sequence_avaxdip_cushion_guard_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: control goal12 matches f467c7a OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
