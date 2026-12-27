"""AVAXUSD dip faster-setting sweep judged on the 45-start test.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Judge: the start-day test from the previous check.  Start $1,000 on every 5th
day of the 224-day tape (days 0,5,...,220; 45 starts).  Walk forward in time
with the AVAX dip rule, 5% risk and the $1,000 slot cap (order = $1,000),
target $1,120 (+12%), floor $970 (-3%).  Floor checked on the worst open mark
and on realised close.  Cost 0.08% round trip charged once on exit.  One
position at a time unless the row says two slots.

Sweeps:
  1. Exit/stop/trail grid around the winner (goal 3,4,5,6,8%; stop 1.5,2.5,
     3.5%; trail off, or 0.5/1.0/1.5% after a +2% gain).  Entry stays
     W15, X2.5%, P0.25, hold 60 min.
  2. Entry sweep: X 2.0/2.5/3.0%, P 0.2/0.3 of X; exits stay goal 5%, stop
     2.5%, no trail, hold 60 min.
  3. Two slots: one position at $1,000 versus two positions at $500 each
     on the same coin; a second signal may open a second position while the
     first is open (one position per signal, max two open at once).  Exits
     are the baseline goal 5%, stop 2.5%, no trail, hold 60 min.

Trail rule: once the trade high reaches entry*(1+2%), a trailing stop at
peak_high*(1-trail) is active; baseline stop remains.  Same-bar ties: stop
wins over goal, goal wins over trail (same as the race core convention).

Winner rule: fastest median days among settings whose floor touches do not
rise above the old baseline floor touches (2 out of 45).  Ties break on fewer
floor touches, then higher pass count, then lower worst days.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C
import sequence_avaxdip_starts_2026_12_21 as ST

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_faster_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_FASTER_RAMBO_REPORT.md"
N_DAYS = ST.N_DAYS
T_END = ST.T_END
START_DAYS = ST.START_DAYS
COST_RT = S.COST_RT
HOLD_BARS = int(S.H_MIN)
TRAIL_AFTER_PCT = 2.0

BASE = dict(goal_pct=5.0, stop_pct=2.5, trail_pct=None,
            X_pct=2.5, pf=0.25, positions=1)


def entry_times(arr, X_pct, pf):
    ts, pxs = S.gen_signals(arr, S.W_MIN, float(X_pct) / 100.0, pf, T_END, 1)
    order = np.argsort(ts, kind="stable")
    return ts[order], pxs[order]


def simulate_exits(arr, ent_t, ent_px, goal_pct, stop_pct,
                   trail_pct=None, trail_after_pct=TRAIL_AFTER_PCT):
    """Simulate exits for fixed entry times/prices; return raw trade dicts."""
    C_arr = arr["C"]
    H_arr = arr["H"]
    L_arr = arr["L"]
    V_arr = arr["V"]
    O_arr = arr["O"]
    G = float(goal_pct) / 100.0
    X = float(stop_pct) / 100.0
    trail_on = trail_pct is not None
    tr = float(trail_pct) / 100.0 if trail_on else 0.0
    ta = float(trail_after_pct) / 100.0
    out = []
    for ti in range(len(ent_t)):
        t = int(ent_t[ti])
        px = float(ent_px[ti])
        if t < 0 or t >= T_END or not np.isfinite(px) or px <= 0:
            continue
        idx0 = t + 1
        idx1 = min(idx0 + HOLD_BARS, T_END)
        M = idx1 - idx0
        if M <= 0:
            continue
        hh = H_arr[idx0:idx1]
        ll = L_arr[idx0:idx1]
        cc = C_arr[idx0:idx1]
        hit_s = ll <= px * (1.0 - X)
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        hit_g = hh >= px * (1.0 + G)
        gi = int(np.argmax(hit_g)) if hit_g.any() else M
        ti_idx = M
        trail_exit_px = None
        if trail_on:
            peak = np.maximum.accumulate(hh)
            active = peak >= px * (1.0 + ta)
            tstop = peak * (1.0 - tr)
            hit_t = active & (ll <= tstop)
            if hit_t.any():
                ti_idx = int(np.argmax(hit_t))
                trail_exit_px = min(float(cc[ti_idx]), float(tstop[ti_idx]))
        cap = M - 1
        # Candidates with first hit inside hold; tie rank: stop < goal < trail
        cands = []
        if si <= cap:
            cands.append((si, 0, "stop", px * (1.0 - X)))
        if gi <= cap:
            cands.append((gi, 1, "goal", px * (1.0 + G)))
        if trail_on and ti_idx <= cap:
            cands.append((ti_idx, 2, "trail", float(trail_exit_px)))
        if cands:
            off, _rank, oc, exit_base = min(cands, key=lambda z: (z[0], z[1]))
        else:
            off = cap
            exit_base = float(cc[cap])
            oc = "time"
        exit_bar = idx0 + off
        minute = t
        exit_minute = exit_bar
        gross = exit_base / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_gross = min(gross, lowest / px - 1.0)
        out.append({
            "entry_t": t,
            "entry_minute": minute,
            "entry_px": px,
            "entry_bar_high": float(H_arr[t]),
            "entry_bar_low": float(L_arr[t]),
            "entry_bar_vol": float(V_arr[t]),
            "exit_bar": exit_bar,
            "exit_minute": exit_minute,
            "exit_base_px": exit_base,
            "exit_bar_high": float(H_arr[exit_bar]),
            "exit_bar_low": float(L_arr[exit_bar]),
            "exit_bar_vol": float(V_arr[exit_bar]),
            "outcome": oc,
            "day": int(minute // 1440),
            "gross_base": gross,
            "net_pct_base": (gross - COST_RT) * 100.0,
            "worst_base_pct": (worst_gross - COST_RT) * 100.0,
            "worst_gross": worst_gross,
            "entry_day": int(minute // 1440),
            "exit_day": int(exit_minute // 1440),
            "entry_hour_utc": int((minute % 1440) // 60),
        })
    out.sort(key=lambda z: (z["entry_minute"], z["entry_t"]))
    return out


def make_raw(arr, X_pct=2.5, pf=0.25, goal_pct=5.0, stop_pct=2.5,
             trail_pct=None):
    et, ep = entry_times(arr, X_pct, pf)
    return simulate_exits(arr, et, ep, goal_pct, stop_pct, trail_pct)


def walk_two_slots(raw, start_minute=0, start=1000.0, target=1120.0,
                   floor=970.0, slot_total=1000.0, risk_pct=0.05,
                   stop_pct=0.025):
    """Walk with up to two concurrent $500 positions on the same coin."""
    half = float(slot_total) / 2.0
    balance = float(start)
    worst_bal = float(start)
    open_pos = []
    opened = []
    closed = []
    floor_touch = None
    passed = False
    pass_minute = None
    max_open = 0

    def close_until(limit_t):
        nonlocal balance, worst_bal, floor_touch, passed, pass_minute, open_pos
        # close all positions with exit_minute <= limit_t, earliest first
        while open_pos:
            open_pos.sort(key=lambda z: (z["exit_minute"], z["entry_minute"]))
            pos = open_pos[0]
            if limit_t is not None and pos["exit_minute"] > limit_t:
                break
            open_pos.pop(0)
            pnl = pos["order_usd"] * pos["net_pct"] / 100.0
            balance += pnl
            worst_bal = min(worst_bal, balance)
            closed.append({
                "entry_minute": pos["entry_minute"],
                "exit_minute": pos["exit_minute"],
                "order_usd": pos["order_usd"],
                "pnl_usd": pnl,
                "net_pct": pos["net_pct"],
                "balance_after": balance,
            })
            if balance <= floor + 1e-9:
                floor_touch = {
                    "at": "close", "entry_minute": pos["entry_minute"],
                    "exit_minute": pos["exit_minute"],
                    "balance_after": round(balance, 4),
                }
                return True
            if balance >= target - 1e-9:
                passed = True
                pass_minute = int(pos["exit_minute"])
                return True
        return False

    ended = False
    for t in raw:
        ent = int(t["entry_minute"])
        if ent < start_minute:
            continue
        # close anything that exits at/before this entry minute
        if close_until(ent):
            ended = True
            break
        if len(open_pos) >= 2:
            continue
        order = min(half, float(risk_pct) * max(0.0, balance)
                    / float(stop_pct))
        if order <= 1e-6:
            continue
        mark = balance
        for q in open_pos:
            mark += q["order_usd"] * min(0.0, q["worst_pct"] / 100.0)
        mark += order * min(0.0, t["worst_base_pct"] / 100.0)
        worst_bal = min(worst_bal, mark)
        if mark <= floor + 1e-9:
            floor_touch = {
                "at": "open_mark", "entry_minute": ent,
                "worst_mark_usd": round(mark, 4),
                "balance_before": round(balance, 4),
            }
            ended = True
            break
        pos = {
            "entry_minute": ent,
            "exit_minute": int(t["exit_minute"]),
            "order_usd": order,
            "net_pct": float(t["net_pct_base"]),
            "worst_pct": float(t["worst_base_pct"]),
            "outcome": t["outcome"],
        }
        open_pos.append(pos)
        opened.append(pos)
        max_open = max(max_open, len(open_pos))
    if not ended and open_pos:
        close_until(None)
    # If no target/floor and no open positions, result is no_target; if
    # open positions remained with no close? all exits are within tape.
    if passed:
        days_abs = pass_minute
        result = "PASS"
    elif floor_touch is not None:
        tm = (floor_touch.get("exit_minute") if floor_touch.get("at") == "close"
              else floor_touch.get("entry_minute"))
        days_abs = tm
        result = "FAIL_floor"
    else:
        days_abs = None
        result = "FAIL_no_target" if closed or opened else "FAIL_no_trades"
    rel_days = (round((days_abs - start_minute) / 1440.0, 4)
                if days_abs is not None else None)
    sizes = [p["order_usd"] for p in opened]
    return {
        "pass": bool(passed),
        "result": result,
        "days": rel_days,
        "final_balance": round(balance, 4),
        "worst_balance": round(worst_bal, 4),
        "trades_executed": len(closed),
        "opened": len(opened),
        "max_open": max_open,
        "avg_trade_size": round(float(np.mean(sizes)), 4) if sizes else None,
        "floor_touch": floor_touch,
    }


def judge(raw, two_slot=False):
    rows = []
    all_sizes = []
    for s in START_DAYS:
        start_min = int(s) * 1440
        if two_slot:
            filt = [t for t in raw if t["entry_minute"] >= start_min]
            if not filt:
                rows.append({
                    "start_day": int(s), "pass": False,
                    "result": "FAIL_no_trades", "days": None,
                    "worst_balance": 1000.0, "floor_touch": None,
                    "trades_executed": 0, "avg_trade_size": None,
                })
                continue
            w = walk_two_slots(filt, start_minute=start_min)
            d = {
                "start_day": int(s), "pass": w["pass"],
                "result": w["result"], "days": w["days"],
                "worst_balance": w["worst_balance"],
                "floor_touch": w["floor_touch"],
                "trades_executed": w["trades_executed"],
                "avg_trade_size": w["avg_trade_size"],
            }
            if w["avg_trade_size"] is not None and w["opened"]:
                # pooled mean approximated by weighted avg size
                all_sizes.extend([w["avg_trade_size"]] * w["opened"])
            rows.append(d)
        else:
            seq = ST.select_seq(raw, start_min)
            if not seq:
                rows.append({
                    "start_day": int(s), "pass": False,
                    "result": "FAIL_no_trades", "days": None,
                    "worst_balance": 1000.0, "floor_touch": None,
                    "trades_executed": 0, "avg_trade_size": None,
                })
                continue
            w = C.walk(seq, start=1000.0, target=1120.0, floor=970.0,
                       slot=1000.0, risk_pct=0.05,
                       stop_pct=2.5 / 100.0, depth=False, cap_slot=True)
            days = None
            if w["pass"]:
                days = round((w["events"][-1]["exit_minute"] - start_min)
                             / 1440.0, 4)
            elif w["floor_touch"]:
                ft = w["floor_touch"]
                tm = (ft.get("exit_minute") if ft.get("at") == "close"
                      else ft.get("entry_minute"))
                days = (round((tm - start_min) / 1440.0, 4)
                        if tm is not None else None)
            sizes = [q.get("order_usd") for q in w["trades"]
                     if q.get("order_usd") is not None]
            all_sizes.extend(sizes)
            rows.append({
                "start_day": int(s), "pass": w["pass"],
                "result": w["result"], "days": days,
                "worst_balance": w["worst_balance"],
                "floor_touch": w["floor_touch"],
                "trades_executed": w["trades_executed"],
                "avg_trade_size": round(float(np.mean(sizes)), 4) if sizes else None,
            })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floors = sum(1 for r in rows if r["floor_touch"] is not None)
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    return {
        "starts": len(rows),
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floors,
        "no_target": no_target,
        "no_trades": no_trades,
        "min_worst_balance": round(float(min(r["worst_balance"] for r in rows)), 4),
        "mean_worst_balance": round(float(np.mean([r["worst_balance"] for r in rows])), 4),
        "avg_trade_size": round(float(np.mean(all_sizes)), 4) if all_sizes else None,
        "total_trades": len(all_sizes),
    }


def setting_label(d):
    pos = "1pos" if d.get("positions", 1) == 1 else "2pos_half"
    tr = "trail_off" if d.get("trail_pct") is None else f"trail{d['trail_pct']:.1f}_after2"
    return (f"G{d['goal_pct']:.0f} S{d['stop_pct']:.1f} {tr} "
            f"X{d['X_pct']:.1f} P{d['pf']:.2f} {pos}")


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — faster setting sweep on the 45-start judge")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.")
    L.append("- Judge: same start-day test, 45 starts (every 5th day, 2026-01-01..2026-08-09), $1,000 start, 5% risk with $1,000 slot cap (order $1,000; two-slot legs $500), target $1,120, floor $970, floor checked on worst open mark and realised close, cost 0.08% round trip, one position at a time unless marked 2pos.")
    L.append("- Trail: active only after the trade high reaches +2%; then trailing stop at peak high minus the trail width. Stop wins same-bar ties over goal; goal wins ties over trail.")
    L.append("")
    L.append("## Key results")
    L.append("")
    old = doc["old_baseline"]
    new = doc["chosen"]
    L.append(f"- Old baseline: median {old['median_days']} days, best {old['best_days']}, worst {old['worst_days']}, floor touches {old['floor_touches']}/45, passes {old['pass_n']}/45, avg trade size ${old['avg_trade_size']:,.2f}, worst balance ${old['min_worst_balance']:,.2f}.")
    L.append(f"- Chosen new setting: **{new['label']}** — median {new['median_days']} days, best {new['best_days']}, worst {new['worst_days']}, floor touches {new['floor_touches']}/45, passes {new['pass_n']}/45, avg trade size ${new['avg_trade_size']:,.2f}, worst balance ${new['min_worst_balance']:,.2f}.")
    L.append(f"- Winner rule: fastest median days with floor touches <= old baseline ({old['floor_touches']}/45).")
    fo = doc["fastest_overall"]
    ff = doc["fewest_floor_setting"]
    L.append(f"- Fastest median overall (not allowed: floors rose): {fo['label']} — median {fo['median_days']} days, floor touches {fo['floor_touches']}/45, passes {fo['pass_n']}/45.")
    L.append(f"- Fewest floor touches overall: {ff['label']} — floors {ff['floor_touches']}/45, median {ff['median_days']} days, passes {ff['pass_n']}/45.")
    L.append(f"- Faster: {doc['faster_is_real']}")
    L.append("")
    L.append("## Two slots versus one slot (baseline exits)")
    L.append("")
    L.append("| Mode | Median days | Best days | Worst days | Floor touches /45 | Passes /45 | Avg trade size $ | Worst balance $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in doc["two_slot_compare"]:
        L.append(f"| {r['mode']} | {r['median_days']} | {r['best_days']} | "
                 f"{r['worst_days']} | {r['floor_touches']} | {r['pass_n']} | "
                 f"{r['avg_trade_size']:,.2f} | {r['min_worst_balance']:,.2f} |")
    L.append(f"- {doc['two_slot_summary']}")
    L.append("")
    L.append("## Full setting table")
    L.append("")
    L.append("| Setting | Median days | Best days | Worst days | Floor touches /45 | Passes /45 |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for r in doc["all_settings"]:
        md = "-" if r["median_days"] is None else f"{r['median_days']:.2f}"
        bd = "-" if r["best_days"] is None else f"{r['best_days']:.2f}"
        wd = "-" if r["worst_days"] is None else f"{r['worst_days']:.2f}"
        mark = " **" if r["label"] == new["label"] else ""
        L.append(f"| {r['label']}{mark} | {md} | {bd} | {wd} | "
                 f"{r['floor_touches']} | {r['pass_n']} |")
    L.append("")
    return "\n".join(L)


def main():
    t0 = time.time()
    arr = ST.load_coin("AVAXUSD")
    # Precompute entry lists per X,P combination.
    entry_cache = {}
    for X in (2.0, 2.5, 3.0):
        for pf in (0.2, 0.25, 0.3):
            if X == 2.5 and pf == 0.25:
                entry_cache[(X, pf)] = entry_times(arr, X, pf)
    # Validate baseline reproduction.
    et_b, ep_b = entry_cache[(2.5, 0.25)]
    raw_base = simulate_exits(arr, et_b, ep_b, 5.0, 2.5, None)
    j_base = judge(raw_base, two_slot=False)
    all_settings = []
    raw_by_cfg = {}

    def add_row(ctx, params, j, note=""):
        row = {
            "category": ctx,
            "label": setting_label({**params, "positions": params.get("positions", 1)}),
            "goal_pct": params["goal_pct"],
            "stop_pct": params["stop_pct"],
            "trail_pct": params["trail_pct"],
            "trail_after_pct": TRAIL_AFTER_PCT if params["trail_pct"] is not None else None,
            "X_pct": params["X_pct"],
            "pullback_frac": params["pf"],
            "positions": params.get("positions", 1),
            "note": note,
            **j,
        }
        all_settings.append(row)
        return row

    base_row = add_row("baseline", BASE, j_base, "old winner")
    # 1. Exit/stop/trail grid.
    exit_rows = []
    for goal in (3.0, 4.0, 5.0, 6.0, 8.0):
        for stop in (1.5, 2.5, 3.5):
            for trail in (None, 0.5, 1.0, 1.5):
                if goal == 5.0 and stop == 2.5 and trail is None:
                    continue  # baseline row already added
                cfg_key = (goal, stop, trail)
                raw = raw_by_cfg.get(("exit", cfg_key))
                if raw is None:
                    raw = simulate_exits(arr, et_b, ep_b, goal, stop, trail)
                    raw_by_cfg[("exit", cfg_key)] = raw
                j = judge(raw, two_slot=False)
                p = {"goal_pct": goal, "stop_pct": stop, "trail_pct": trail,
                     "X_pct": 2.5, "pf": 0.25, "positions": 1}
                row = add_row("exit_sweep", p, j)
                exit_rows.append(row)
    # 2. Entry sweep at baseline exits.
    entry_rows = []
    for X in (2.0, 2.5, 3.0):
        for pf in (0.2, 0.3):
            if (X, pf) not in entry_cache:
                entry_cache[(X, pf)] = entry_times(arr, X, pf)
            et, ep = entry_cache[(X, pf)]
            raw = simulate_exits(arr, et, ep, 5.0, 2.5, None)
            raw_by_cfg[("entry", X, pf)] = raw
            j = judge(raw, two_slot=False)
            p = {"goal_pct": 5.0, "stop_pct": 2.5, "trail_pct": None,
                 "X_pct": X, "pf": pf, "positions": 1}
            row = add_row("entry_sweep", p, j)
            entry_rows.append(row)
    # 3. Two slots on baseline exits.
    j_two = judge(raw_base, two_slot=True)
    p_two = dict(BASE)
    p_two["positions"] = 2
    row_two = add_row("two_slots", p_two, j_two, "two $500 legs at once on same coin")
    two_compare = [
        {"mode": "1 position ($1,000)", **{k: base_row[k] for k in (
            "median_days", "best_days", "worst_days", "floor_touches",
            "pass_n", "avg_trade_size", "min_worst_balance")}},
        {"mode": "2 positions ($500 each)", **{k: row_two[k] for k in (
            "median_days", "best_days", "worst_days", "floor_touches",
            "pass_n", "avg_trade_size", "min_worst_balance")}},
    ]
    # Winner selection: floor touches must not rise above baseline.
    allowed = [r for r in all_settings
               if r["floor_touches"] <= base_row["floor_touches"]
               and r["median_days"] is not None]
    if allowed:
        chosen = min(allowed, key=lambda r: (
            r["median_days"], r["floor_touches"], -r["pass_n"],
            r["worst_days"] if r["worst_days"] is not None else 1e9))
    else:
        chosen = base_row
    # Fewest floor touches and fastest overall context.
    fastest_all = min(
        [r for r in all_settings if r["median_days"] is not None],
        key=lambda r: r["median_days"])
    fewest_floors = min(
        all_settings,
        key=lambda r: (r["floor_touches"],
                       r["median_days"] if r["median_days"] is not None else 1e9))
    # Two-slot answer.
    two_faster = (row_two["median_days"] is not None
                  and base_row["median_days"] is not None
                  and row_two["median_days"] < base_row["median_days"])
    two_no_extra = row_two["floor_touches"] <= base_row["floor_touches"]
    if two_faster and two_no_extra:
        two_summary = (f"Two slots reach the target sooner: median "
                       f"{row_two['median_days']} vs {base_row['median_days']} "
                       f"days, with no extra floor touches "
                       f"({row_two['floor_touches']} vs {base_row['floor_touches']}).")
    elif two_faster and not two_no_extra:
        two_summary = (f"Two slots reach the target sooner ({row_two['median_days']} vs "
                       f"{base_row['median_days']} days) but add floor touches "
                       f"({row_two['floor_touches']} vs {base_row['floor_touches']}).")
    else:
        two_summary = (f"Two slots do not reach the target sooner: median "
                       f"{row_two['median_days']} vs {base_row['median_days']} "
                       f"days; floor touches {row_two['floor_touches']} vs "
                       f"{base_row['floor_touches']}.")
    # Real gain vs bigger bet.
    old_size = base_row["avg_trade_size"]
    new_size = chosen["avg_trade_size"]
    old_worst = base_row["min_worst_balance"]
    new_worst = chosen["min_worst_balance"]
    same_size = abs((new_size or 0) - (old_size or 0)) <= 1e-6
    if same_size:
        base_txt = (f"Not a bigger bet: average trade size is the same "
                    f"(${new_size:,.2f} vs ${old_size:,.2f}), floor touches "
                    f"{chosen['floor_touches']} vs {base_row['floor_touches']}, "
                    f"worst balance ${new_worst:,.2f} vs ${old_worst:,.2f}.")
        if chosen["pass_n"] < base_row["pass_n"]:
            faster_is_real = (
                base_txt + f" But it is not a broad gain: passes fall from "
                f"{base_row['pass_n']}/45 to {chosen['pass_n']}/45, so the faster "
                "median is over fewer, luckier passes.")
        else:
            faster_is_real = base_txt + (f" Passes are {chosen['pass_n']}/45 "
                                         f"vs {base_row['pass_n']}/45, so it is a real gain.")
    elif (new_size or 0) < (old_size or 0):
        faster_is_real = (
            f"Not a bigger bet: average trade size is smaller "
            f"(${new_size:,.2f} vs ${old_size:,.2f}); worst balance is "
            f"${new_worst:,.2f} vs ${old_worst:,.2f}; floor touches "
            f"{chosen['floor_touches']} vs {base_row['floor_touches']}; passes "
            f"{chosen['pass_n']}/45 vs {base_row['pass_n']}/45.")
    else:
        faster_is_real = (
            f"Bigger bet: average trade size is ${new_size:,.2f} vs "
            f"${old_size:,.2f}; worst balance is ${new_worst:,.2f} vs "
            f"${old_worst:,.2f}; floor touches {chosen['floor_touches']} vs "
            f"{base_row['floor_touches']}; passes {chosen['pass_n']}/45 vs "
            f"{base_row['pass_n']}/45.")
    doc = {
        "format": "scout_sequence_avaxdip_faster_result_v1",
        "kind": "sequence_avaxdip_faster_exit_entry_twoslot_startday",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "tape": {"file": "race_bars_back.npz", "start": "2026-01-01",
                 "end": "2026-08-12", "days": N_DAYS, "cost_rt": COST_RT},
        "judge": {
            "name": "start_day_45",
            "start_days": START_DAYS,
            "starts": len(START_DAYS),
            "start_balance": 1000.0, "target": 1120.0, "floor": 970.0,
            "risk_pct": 0.05, "slot_usd": 1000.0,
            "sizing": "one slot: notional=min(1000, 0.05*balance/0.025)=1000; two slots: half each, notional=min(500, 0.05*balance/0.025)=500 per leg; max 2 open on AVAX",
            "floor_check": "open worst mark and realised close",
            "fill": "plain next 1m open",
            "trail_rule": "active after +2% high; trailing stop = peak high * (1 - trail); stop > goal > trail on same-bar ties",
            "winner_rule": "fastest median days with floor touches <= old baseline floor touches; ties fewer floors, more passes, lower worst days",
        },
        "old_baseline": base_row,
        "chosen": chosen,
        "fastest_overall": fastest_all,
        "fewest_floor_setting": fewest_floors,
        "faster_is_real": faster_is_real,
        "two_slot_compare": two_compare,
        "two_slot_summary": two_summary,
        "all_settings": all_settings,
    }
    out = C.clean(doc)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    report = build_report(out)
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD} elapsed={time.time()-t0:.2f}s")
    print("baseline", base_row["label"], base_row["pass_n"], base_row["median_days"],
          base_row["best_days"], base_row["worst_days"], base_row["floor_touches"])
    print("chosen", chosen["label"], chosen["pass_n"], chosen["median_days"],
          chosen["best_days"], chosen["worst_days"], chosen["floor_touches"])
    print("fastest_all", fastest_all["label"], fastest_all["median_days"], fastest_all["floor_touches"])
    print("fewest", fewest_floors["label"], fewest_floors["median_days"], fewest_floors["floor_touches"])
    print("two", row_two["label"], row_two["median_days"], row_two["floor_touches"], row_two["pass_n"])
    print("faster_is_real", faster_is_real)


if __name__ == "__main__":
    main()
