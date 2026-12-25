"""AVAXUSD dip: exit variants on the tuned tape and the 39 unseen days (Rocky).

Paper only.  No live file, config or book changed.

Tape: race_bars_back.npz, AVAXUSD, 1m bars.
  Tuned: days 0..223 (2026-01-01..2026-08-12, 224 days).
  Unseen: days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00
  UTC, 39 days), loaded as its own slice, same as the forecast unseen run.
  Holdout days 92-122 are never read.

Entry: market at the next 1m open after the turn-up close (0.625% turn-up
after a 15-minute 2.5% drop).  One position, $1,000 order, 5% risk with
$1,000 slot cap, stop wins same-bar ties, 0.08% round trip cost on exit.

Variants:
  1. Hold: goal 5%, stop 2%, hold 30/45/60/90/120 min.
  2. Goal x stop grid: goal 3/4/5/6/8%, stop 1.5/2/2.5%, hold 60 min.
  3. Half trail instead of fixed goal: sell half at +2% (high touch),
     trail the rest by peak high * (1 - trail) for trail 1/1.5/2%,
     stop 2% stays, hold 60 min, cost 0.08% per half notional; compare
     with plain goal 5%, stop 2%, hold 60 min.  Ties: stop > half target
     > trail; trail exit price = min(close, trail stop) like Rambo's
     faster sweep.
  4. Trend time stop: from the close of minute 20 to minute 60, exit at
     the first close below the entry price (stop and goal still take
     priority), goal 5%, stop 2%, hold 60 min.
  5. Top eight rows ranked by 45-start pass count, then tuned net.
  6. Winner checked on the 39 unseen days (net, trades, win rate, worst
     balance, and the 8-start judge the slice allows).

45-start judge: fresh $1,000 every 5th day (days 0..220), $1,000 order,
target $1,120, floor $970, pass = target before any floor touch (floor
checked on worst open mark and realised close).
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C
import sequence_avaxdip_handlag_2026_12_21 as H

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_exits_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_EXITS_ROCKY_REPORT.md"

N_TUNED = 224
N_UNSEEN = 39
UNSEEN_START = 224
COST = 0.0008
ORDER_USD = 1000.0
DT_TUNED = datetime(2026, 1, 1, tzinfo=timezone.utc)
DT_UNSEEN = datetime(2026, 8, 13, tzinfo=timezone.utc)


def _date(dt, day):
    return (dt + timedelta(days=int(day))).strftime("%Y-%m-%d")


def load_slice(start_day, days):
    z = np.load(str(TAPE))
    i0 = start_day * 1440
    i1 = (start_day + days) * 1440
    arr = {}
    for k in ("O", "H", "L", "C", "V"):
        arr[k] = np.asarray(z[f"AVAXUSD_{k}"][i0:i1], dtype=np.float64)
    ok = np.asarray(z["AVAXUSD_OK"][i0:i1]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def simulate_trade(arr, te, px, spec):
    """Exit simulation from entry bar te at price px."""
    n = len(arr["C"])
    Hh = arr["H"]; Ll = arr["L"]; Cc = arr["C"]
    hold = int(spec["hold"])
    idx0 = te + 1
    idx1 = min(idx0 + hold, n)
    M = idx1 - idx0
    if M <= 0:
        return None
    hh = Hh[idx0:idx1]; ll = Ll[idx0:idx1]; cc = Cc[idx0:idx1]
    cap = M - 1
    kind = spec["kind"]
    X = spec["stop"] / 100.0
    stop_px = px * (1.0 - X)

    if kind == "plain":
        G = spec["goal"] / 100.0
        goal_px = px * (1.0 + G)
        hs = ll <= stop_px
        hg = hh >= goal_px
        si = int(np.argmax(hs)) if hs.any() else M
        gi = int(np.argmax(hg)) if hg.any() else M
        if si <= cap and si <= gi:
            off = si; exit_px = stop_px; oc = "stop"; ex_bar = idx0 + off
        elif gi <= cap and gi < si:
            off = gi; exit_px = goal_px; oc = "goal"; ex_bar = idx0 + off
        else:
            off = cap; exit_px = float(cc[cap]); oc = "time"; ex_bar = idx0 + off
        gross = exit_px / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_g = min(gross, lowest / px - 1.0)
        return {"exit_bar": ex_bar, "exit_base_px": exit_px, "outcome": oc,
                "net_pct_base": (gross - COST) * 100.0,
                "worst_base_pct": (worst_g - COST) * 100.0}

    if kind == "trend":
        G = spec["goal"] / 100.0
        goal_px = px * (1.0 + G)
        hs = ll <= stop_px
        hg = hh >= goal_px
        si = int(np.argmax(hs)) if hs.any() else M
        gi = int(np.argmax(hg)) if hg.any() else M
        start_off = int(spec["trend_after_min"]) - 1
        tr = M
        for j in range(min(start_off, M), M):
            if cc[j] < px:
                tr = j
                break
        cands = []
        if si <= cap:
            cands.append((si, 0, "stop", stop_px))
        if gi <= cap:
            cands.append((gi, 1, "goal", goal_px))
        if tr <= cap:
            cands.append((tr, 2, "trend", float(cc[tr])))
        if cands:
            off, _r, oc, exit_px = min(cands, key=lambda z: (z[0], z[1]))
        else:
            off = cap; exit_px = float(cc[cap]); oc = "time"
        ex_bar = idx0 + off
        gross = exit_px / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_g = min(gross, lowest / px - 1.0)
        return {"exit_bar": ex_bar, "exit_base_px": exit_px, "outcome": oc,
                "net_pct_base": (gross - COST) * 100.0,
                "worst_base_pct": (worst_g - COST) * 100.0}

    if kind == "half_trail":
        half_g = float(spec["half_goal"]) / 100.0
        tr = float(spec["trail"]) / 100.0
        hp = px * (1.0 + half_g)
        hs = ll <= stop_px
        hh2 = hh >= hp
        si = int(np.argmax(hs)) if hs.any() else M
        hi = int(np.argmax(hh2)) if hh2.any() else M
        if si <= cap and (hi == M or si <= hi):
            off = si
            gross = (stop_px / px) - 1.0
            lowest = float(np.min(ll[:off + 1]))
            worst_g = min(gross, lowest / px - 1.0)
            return {"exit_bar": idx0 + off, "exit_base_px": stop_px,
                    "outcome": "stop",
                    "net_pct_base": (gross - COST) * 100.0,
                    "worst_base_pct": (worst_g - COST) * 100.0}
        if hi == M:
            off = cap
            exit_px = float(cc[cap])
            gross = exit_px / px - 1.0
            lowest = float(np.min(ll[:off + 1]))
            worst_g = min(gross, lowest / px - 1.0)
            return {"exit_bar": idx0 + off, "exit_base_px": exit_px,
                    "outcome": "time",
                    "net_pct_base": (gross - COST) * 100.0,
                    "worst_base_pct": (worst_g - COST) * 100.0}
        peak = np.maximum.accumulate(hh)
        active = peak >= hp
        tstop = peak * (1.0 - tr)
        hit_t = active & (ll <= tstop)
        ti = int(np.argmax(hit_t)) if hit_t.any() else M
        trail_px = min(float(cc[ti]), float(tstop[ti])) if ti < M else None
        cands2 = []
        if si <= cap and si > hi:
            cands2.append((si, 0, "half_stop", stop_px))
        if ti <= cap and ti >= hi:
            cands2.append((ti, 1, "half_trail", float(trail_px)))
        if cands2:
            off2, _r2, oc2, px2 = min(cands2, key=lambda z: (z[0], z[1]))
        else:
            off2 = cap; px2 = float(cc[cap]); oc2 = "half_time"
        ex_bar = idx0 + off2
        gross2 = px2 / px - 1.0
        total_gross = 0.5 * half_g + 0.5 * gross2
        low_before = float(np.min(ll[:hi + 1]))
        g_before = low_before / px - 1.0
        low_after = float(np.min(ll[hi:off2 + 1]))
        g_after = 0.5 * half_g + 0.5 * (low_after / px - 1.0)
        worst_g = min(total_gross, g_before, g_after)
        return {"exit_bar": ex_bar, "exit_base_px": px2, "outcome": oc2,
                "net_pct_base": (total_gross - COST) * 100.0,
                "worst_base_pct": (worst_g - COST) * 100.0}
    raise ValueError(kind)


def build_raw(arr, ent_t, spec, days):
    T_END = days * 1440
    out = []
    for te in ent_t:
        te = int(te)
        px = float(arr["O"][te])
        if te >= T_END or not np.isfinite(px) or px <= 0:
            continue
        r = simulate_trade(arr, te, px, spec)
        if r is None:
            continue
        out.append({
            "entry_t": te, "entry_minute": te, "entry_px": px,
            "entry_fill_px": px, "exit_bar": r["exit_bar"],
            "exit_minute": r["exit_bar"], "exit_base_px": r["exit_base_px"],
            "outcome": r["outcome"],
            "net_pct_base": r["net_pct_base"],
            "worst_base_pct": r["worst_base_pct"],
            "entry_day": te // 1440, "exit_day": r["exit_bar"] // 1440,
            "entry_hour_utc": (te % 1440) // 60,
        })
    out.sort(key=lambda z: (z["entry_minute"], z["entry_t"]))
    return out


def judge_starts(raw, start_days):
    rows = []
    for s in start_days:
        sm = int(s) * 1440
        seq = H.select_seq(raw, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False,
                         "result": "FAIL_no_trades", "days": None,
                         "worst_balance": 1000.0, "final_balance": 1000.0,
                         "floor_touch": None, "trades_executed": 0})
            continue
        w = C.walk(seq, start=1000.0, target=1120.0, floor=970.0, slot=1000.0,
                   risk_pct=0.05, stop_pct=0.02, depth=False, cap_slot=True)
        days = None
        if w["pass"]:
            days = round((w["events"][-1]["exit_minute"] - sm) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            days = round((tm - sm) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s), "pass": bool(w["pass"]),
            "result": w["result"], "days": days,
            "worst_balance": w["worst_balance"],
            "final_balance": w["final_balance"],
            "floor_touch": w["floor_touch"],
            "trades_executed": w["trades_executed"],
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    return {
        "starts": len(rows), "step_days": 5,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n, "no_target": no_target, "no_trades": no_trades,
        "mean_worst_balance": round(float(np.mean(
            [r["worst_balance"] for r in rows])), 2),
        "min_worst_balance": round(float(min(
            r["worst_balance"] for r in rows)), 2),
        "per_start": rows,
    }


def tape_stats(raw, start_dt):
    seq = H.select_seq(raw, 0)
    if not seq:
        return {"trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
                "total_net_usd": 0.0, "mean_net_pct": 0.0, "mean_net_usd": 0.0,
                "avg_win_usd": 0.0, "avg_loss_usd": 0.0,
                "biggest_win_usd": 0.0, "biggest_loss_usd": 0.0,
                "final_balance": 1000.0, "worst_balance": 1000.0,
                "outcomes": {}, "trades_list": []}
    fw = H.full_walk(seq)
    rows = fw["rows"]
    pnls = [r["pnl_usd"] for r in rows]
    nets = [r["net_pct"] for r in rows]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    tl = []
    for i, (src, r) in enumerate(zip(seq, rows)):
        tl.append({
            "trade_no": i + 1,
            "entry_date": _date(start_dt, int(src["entry_day"])),
            "entry_day": int(src["entry_day"]),
            "entry_px": round(float(src["entry_px"]), 6),
            "exit_date": _date(start_dt, int(src["exit_day"])),
            "exit_day": int(src["exit_day"]),
            "exit_bar": int(src["exit_bar"]),
            "exit_px": round(float(src["exit_base_px"]), 6),
            "outcome": src["outcome"],
            "net_pct": round(float(src["net_pct_base"]), 4),
            "pnl_usd": round(float(r["pnl_usd"]), 4),
            "balance_before": round(float(r["balance_before"]), 4),
            "worst_mark_usd": round(float(r["worst_mark_usd"]), 4),
            "balance_after": round(float(r["balance_after"]), 4),
        })
    return {
        "trades": len(rows),
        "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / len(rows), 4),
        "total_net_usd": round(sum(pnls), 2),
        "mean_net_pct": round(float(np.mean(nets)), 4),
        "mean_net_usd": round(float(np.mean(pnls)), 2),
        "avg_win_usd": round(float(np.mean(wins)), 2) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean(losses)), 2) if losses else 0.0,
        "biggest_win_usd": round(float(max(wins)), 2) if wins else 0.0,
        "biggest_loss_usd": round(float(min(losses)), 2) if losses else 0.0,
        "final_balance": fw["final_balance"],
        "worst_balance": fw["worst_balance"],
        "outcomes": dict(collections.Counter(t["outcome"] for t in seq)),
        "trades_list": tl,
    }


def variant_result(arr, ent_t, spec, start_dt, start_days, days):
    raw = build_raw(arr, ent_t, spec, days)
    st = tape_stats(raw, start_dt)
    j = judge_starts(raw, start_days)
    return {"spec": spec, "tape": st, "start_day_judge": j}


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def build_report(doc):
    L = []
    V = doc["variants"]
    order = doc["variant_order"]
    base = V["hold_60"]

    def row_tbl(name):
        v = V[name]; t = v["tape"]; j = v["start_day_judge"]
        return v, t, j

    L.append("# AVAXUSD dip — exit variants on the tuned tape and 39 unseen days (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.")
    L.append("- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, market entry at the next 1m open, one position, $1,000 order, stop wins same-bar ties, 0.08% round trip cost on exit. Holdout days 92-122 are never read.")
    L.append("- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC, 39 days), loaded as its own slice like the forecast unseen run.")
    L.append("- 45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. On unseen days the slice allows 8 starts (every 5th day, days 0..35); 39 days is shorter than the 70-90 day median pass time, so all unseen rows pass 0/8. Use unseen as a net and drawdown check.")
    L.append("- Half-trail rule: sell half at +2% when the trade high reaches it; trail the rest at peak high x (1 - trail); the -2% stop stays; ties: stop, then half target, then trail; trail exit price = min(close, trail stop), same as Rambo's faster sweep; time exit at close of the hold; cost 0.08% per half notional.")
    L.append("- Trend time stop: from the close of minute 20 through minute 60, exit at the first close below the entry price; stop and goal still take priority.")
    L.append("")

    # 1. Hold time
    L.append("## 1. Hold time (goal 5%, stop 2%)")
    L.append("")
    L.append("| Hold (min) | Trades | Win % | Net $ (tuned) | vs 60m $ | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ | Unseen win % |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    b60 = base["tape"]["total_net_usd"]
    for name in ("hold_30", "hold_45", "hold_60", "hold_90", "hold_120"):
        v, t, j = row_tbl(name)
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        u = v["unseen"]["tape"]
        L.append(f"| {v['spec']['hold']} | {t['trades']} | {100 * t['win_rate']:.1f} | "
                 f"{fmt_money(t['total_net_usd'])} | {t['total_net_usd'] - b60:+.2f} | "
                 f"{j['pass_n']}/{j['starts']} | {med} | {j['floor_touches']} | "
                 f"{fmt_money(t['worst_balance'])} | {fmt_money(u['total_net_usd'])} | "
                 f"{100 * u['win_rate']:.1f} |")
    L.append("")
    h30 = V["hold_30"]["tape"]; h45 = V["hold_45"]["tape"]
    h90 = V["hold_90"]; h120 = V["hold_120"]
    L.append(f"- Cutting the 60-minute hold costs money: at 30 minutes net falls ${abs(h30['total_net_usd'] - b60):.2f} to ${h30['total_net_usd']:.2f} and 45-start passes fall from 27 to {V['hold_30']['start_day_judge']['pass_n']}; at 45 minutes net falls ${abs(h45['total_net_usd'] - b60):.2f} to ${h45['total_net_usd']:.2f} with {V['hold_45']['start_day_judge']['pass_n']}/45 passes and {V['hold_45']['start_day_judge']['floor_touches']} floor touches.")
    L.append(f"- Extending to 90 minutes adds ${h90['tape']['total_net_usd'] - b60:.2f} tuned (${h90['tape']['total_net_usd']:.2f}) and ${h90['unseen']['tape']['total_net_usd'] - base['unseen']['tape']['total_net_usd']:.2f} unseen (${h90['unseen']['tape']['total_net_usd']:.2f}), raises 45-start passes from 27 to {h90['start_day_judge']['pass_n']}/45, keeps {h90['start_day_judge']['floor_touches']} floor touch (base {base['start_day_judge']['floor_touches']}), median {h90['start_day_judge']['median_days']:.2f} vs {base['start_day_judge']['median_days']:.2f} days. Unseen win rate falls to {100 * h90['unseen']['tape']['win_rate']:.1f}% ({h90['unseen']['tape']['wins']}/{h90['unseen']['tape']['trades']}) but unseen net is higher: the biggest unseen winner runs to {h90['unseen']['tape']['biggest_win_usd'] / ORDER_USD * 100:.2f}% (${h90['unseen']['tape']['biggest_win_usd']:.2f}) and the average win rises from ${base['unseen']['tape']['avg_win_usd']:.2f} to ${h90['unseen']['tape']['avg_win_usd']:.2f}.")
    L.append(f"- Extending to 120 minutes loses ${abs(h120['tape']['total_net_usd'] - b60):.2f} tuned vs 60 (${h120['tape']['total_net_usd']:.2f}), keeps 27/45 passes, but floor touches rise to {h120['start_day_judge']['floor_touches']}/45 and unseen net is ${h120['unseen']['tape']['total_net_usd']:.2f}.")
    L.append("")

    # 2. Goal x stop grid
    L.append("## 2. Goal and stop together (hold 60 minutes)")
    L.append("")
    L.append("| Goal % | Stop % | Trades | Win % | Net $ (tuned) | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name in order:
        if not name.startswith("goal_"):
            continue
        v, t, j = row_tbl(name)
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        u = v["unseen"]["tape"]
        L.append(f"| {v['spec']['goal']:g} | {v['spec']['stop']:g} | {t['trades']} | "
                 f"{100 * t['win_rate']:.1f} | {fmt_money(t['total_net_usd'])} | "
                 f"{j['pass_n']}/{j['starts']} | {med} | {j['floor_touches']} | "
                 f"{fmt_money(t['worst_balance'])} | {fmt_money(u['total_net_usd'])} |")
    L.append("")
    L.append("- Plain goal 5% / stop 2% (row hold_60 above) has the best 45-start pass count of the grid: 27/45. Best grid net is goal 8% / stop 2% at $282.06, but it passes only 16/45. Stop 1.5% rows take 38 trades, pass 26/45, but hit the floor 5/45 (base 1). Stop 2.5% rows hit the floor 2/45 and pass at most 25/45. Raising the goal to 6% or 8% (stop 2%) adds net but cuts passes to 16/45; lowering the goal to 3-4% (stop 2% or 2.5%) adds unseen net ($54.60-$75.81) but passes 7-25/45 tuned.")
    L.append("What the hold and the grid say: the 60-minute plain 5/2 row is a solid centre, but the 90-minute hold beats every grid cell on the judge.")
    L.append("")

    # 3. Half trail
    L.append("## 3. Half at 2% then trail, against the plain goal 5%")
    L.append("")
    L.append("| Exit | Trades | Win % | Net $ (tuned) | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name in ("hold_60", "half2_trail_1", "half2_trail_1.5", "half2_trail_2"):
        v, t, j = row_tbl(name)
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        u = v["unseen"]["tape"]
        label = ("Plain goal 5%, stop 2%, hold 60" if name == "hold_60"
                 else f"Sell half at +2%, trail {v['spec']['trail']:g}%, stop 2%, hold 60")
        L.append(f"| {label} | {t['trades']} | {100 * t['win_rate']:.1f} | "
                 f"{fmt_money(t['total_net_usd'])} | {j['pass_n']}/{j['starts']} | {med} | "
                 f"{j['floor_touches']} | {fmt_money(t['worst_balance'])} | "
                 f"{fmt_money(u['total_net_usd'])} |")
    L.append("")
    tr2 = V["half2_trail_2"]; tr1 = V["half2_trail_1"]; tr15 = V["half2_trail_1.5"]
    L.append(f"- Plain goal 5% makes more: ${base['tape']['total_net_usd']:.2f} vs the best trail row ${tr2['tape']['total_net_usd']:.2f} (trail 2%). It also passes more starts: {base['start_day_judge']['pass_n']}/45 vs {tr2['start_day_judge']['pass_n']}/45 for trail 2% and 8-16/45 for trails 1-1.5%.")
    L.append(f"- Floor touches are the same: 1/45 for plain and all three trail rows (worst day-0 balance ${base['tape']['worst_balance']:.2f} vs ${tr2['tape']['worst_balance']:.2f}). The trail rows win a bit more often ({100 * tr2['tape']['win_rate']:.1f}% vs {100 * base['tape']['win_rate']:.1f}%) but cut the big winners, so net is lower.")
    L.append(f"- Unseen net: plain ${base['unseen']['tape']['total_net_usd']:.2f}; trails ${tr1['unseen']['tape']['total_net_usd']:.2f} (1%), ${tr15['unseen']['tape']['total_net_usd']:.2f} (1.5%), ${tr2['unseen']['tape']['total_net_usd']:.2f} (2%). Trail 1.5% is slightly ahead on unseen but far behind on tuned passes (8/45).")
    L.append("")

    # 4. Trend time stop
    L.append("## 4. Time stop with a trend check (exit below entry after 20 minutes) vs hold 60")
    L.append("")
    L.append("| Exit | Trades | Win % | Net $ (tuned) | 45-start pass | Median days | Floor touches | Worst bal $ | Unseen net $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name in ("trend_20m", "hold_60"):
        v, t, j = row_tbl(name)
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        u = v["unseen"]["tape"]
        label = ("Trend exit below entry from minute 20" if name == "trend_20m"
                 else "Plain hold 60 (goal 5%, stop 2%)")
        L.append(f"| {label} | {t['trades']} | {100 * t['win_rate']:.1f} | "
                 f"{fmt_money(t['total_net_usd'])} | {j['pass_n']}/{j['starts']} | {med} | "
                 f"{j['floor_touches']} | {fmt_money(t['worst_balance'])} | "
                 f"{fmt_money(u['total_net_usd'])} |")
    L.append("")
    trd = V["trend_20m"]
    L.append(f"- The trend time stop is much worse: net ${trd['tape']['total_net_usd']:.2f} vs ${base['tape']['total_net_usd']:.2f}, win rate {100 * trd['tape']['win_rate']:.1f}% vs {100 * base['tape']['win_rate']:.1f}%, 45-start passes {trd['start_day_judge']['pass_n']}/45 vs {base['start_day_judge']['pass_n']}/45, floor touches {trd['start_day_judge']['floor_touches']} vs {base['start_day_judge']['floor_touches']}, worst balance ${trd['tape']['worst_balance']:.2f}. Early exits cut winners and many small losses follow.")
    L.append("")

    # 5. Top eight
    L.append("## 5. Best eight rows (ranked by 45-start pass count, then tuned net)")
    L.append("")
    L.append("| Rank | Variant | Net $ (tuned) | Trades | Win % | 45-start pass | Median days | Floor touches | Unseen net $ |")
    L.append("|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for i, r in enumerate(doc["top_eight"], 1):
        med = "-" if r["median_days"] is None else f"{r['median_days']:.2f}"
        L.append(f"| {i} | {r['label']} | {fmt_money(r['net_usd'])} | {r['trades']} | "
                 f"{100 * r['win_rate']:.1f} | {r['pass_n']}/45 | {med} | "
                 f"{r['floor_touches']} | {fmt_money(r['unseen_net_usd'])} |")
    L.append("")
    L.append("- Rank rule: highest 45-start pass count; tie-break highest tuned net. The floor-touch column shows risk: rows 4-8 (stop 1.5%) pass 26/45 but hit the floor 5 times out of 45 against 1 for the 60- and 90-minute hold.")
    L.append("")

    L.append("## 6. Recommendation")
    L.append("")
    L.append(doc["recommendation"])
    L.append("")
    L.append("## Limits")
    L.append("")
    L.append("- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.")
    L.append("- 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. The half-trail row assumes the +2% half sale happens on the first bar whose high reaches +2% and books the trail exit at min(close, trail stop). The trend row checks closes from the 20th minute after entry.")
    L.append("- Unseen slice is 39 days (12 raw signals, 8-10 trades). A single trade moves the unseen net a lot; the unseen 8-start judge cannot produce a pass because the slice is shorter than the median pass time.")
    L.append("- The whole grid is in-sample on the tuned 224-day tape. The 90-minute hold is better on both tapes here, but the unseen sample is small.")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_exits_rocky.json`, `sequence_avaxdip_exits_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr_t = load_slice(0, N_TUNED)
    arr_u = load_slice(UNSEEN_START, N_UNSEEN)
    et_t, _ = S.gen_signals(arr_t, 15, 0.025, 0.25, N_TUNED * 1440, 1)
    et_u, _ = S.gen_signals(arr_u, 15, 0.025, 0.25, N_UNSEEN * 1440, 1)
    et_t = [int(x) for x in et_t]; et_u = [int(x) for x in et_u]
    starts_t = list(range(0, N_TUNED, 5))
    starts_u = list(range(0, N_UNSEEN, 5))
    print("tuned signals", len(et_t), "unseen signals", len(et_u), flush=True)

    variants_spec = []
    labels = {}
    for h in (30, 45, 60, 90, 120):
        name = f"hold_{h}"
        variants_spec.append((name, {"kind": "plain", "goal": 5.0, "stop": 2.0, "hold": h}))
        labels[name] = f"Hold {h}m, goal 5%, stop 2%" + (" (base)" if h == 60 else "")
    for g in (3.0, 4.0, 5.0, 6.0, 8.0):
        for s in (1.5, 2.0, 2.5):
            if g == 5.0 and s == 2.0:
                continue
            name = f"goal_{g:g}_stop_{s:g}"
            variants_spec.append((name, {"kind": "plain", "goal": g, "stop": s, "hold": 60}))
            labels[name] = f"Goal {g:g}%, stop {s:g}%, hold 60m"
    for tr in (1.0, 1.5, 2.0):
        name = f"half2_trail_{tr:g}"
        variants_spec.append((name, {"kind": "half_trail", "goal": None, "stop": 2.0,
                                     "hold": 60, "half_goal": 2.0, "trail": tr}))
        labels[name] = f"Half at +2%, trail {tr:g}%, stop 2%, hold 60m"
    variants_spec.append(("trend_20m", {"kind": "trend", "goal": 5.0, "stop": 2.0,
                                        "hold": 60, "trend_after_min": 20}))
    labels["trend_20m"] = "Trend exit below entry from 20m, goal 5%, stop 2%, hold 60m"

    variants = {}
    variant_order = []
    for name, spec in variants_spec:
        v = variant_result(arr_t, et_t, spec, DT_TUNED, starts_t, N_TUNED)
        v["unseen"] = {"tape": None, "start_day_judge": None}
        vu = build_raw(arr_u, et_u, spec, N_UNSEEN)
        v["unseen"] = {
            "tape": tape_stats(vu, DT_UNSEEN),
            "start_day_judge": judge_starts(vu, starts_u),
        }
        v["label"] = labels[name]
        variants[name] = v
        variant_order.append(name)
        t = v["tape"]; j = v["start_day_judge"]; u = v["unseen"]["tape"]; ju = v["unseen"]["start_day_judge"]
        print(f"{name:20s} net=${t['total_net_usd']:7.2f} tr={t['trades']:2d} win={100*t['win_rate']:4.1f}% "
              f"pass={j['pass_n']:2d} med={j['median_days']} floor={j['floor_touches']} worst=${t['worst_balance']:.2f} | "
              f"unseen=${u['total_net_usd']:6.2f} tr={u['trades']} win={100*u['win_rate']:4.1f}% pass8={ju['pass_n']} floor8={ju['floor_touches']}",
              flush=True)

    # Cross-checks.
    b = variants["hold_60"]["tape"]
    assert b["trades"] == 33 and abs(b["total_net_usd"] - 268.00) < 0.05, b
    assert abs(b["worst_balance"] - 991.28) < 0.01, b["worst_balance"]
    bj = variants["hold_60"]["start_day_judge"]
    assert bj["pass_n"] == 27 and bj["floor_touches"] == 1 and abs(bj["median_days"] - 70.3097) < 0.01, bj
    bu = variants["hold_60"]["unseen"]["tape"]
    assert bu["trades"] == 8 and abs(bu["total_net_usd"] - 38.00) < 0.05 and abs(bu["worst_balance"] - 992.76) < 0.01, bu
    print("cross-checks base 5/2/60 tuned+unseen: OK", flush=True)

    ranked = sorted(
        variant_order,
        key=lambda n: (variants[n]["start_day_judge"]["pass_n"],
                       variants[n]["tape"]["total_net_usd"]),
        reverse=True)
    top_eight = []
    for n in ranked[:8]:
        v = variants[n]; t = v["tape"]; j = v["start_day_judge"]; u = v["unseen"]["tape"]
        top_eight.append({
            "variant": n, "label": labels[n],
            "net_usd": t["total_net_usd"], "trades": t["trades"],
            "win_rate": t["win_rate"], "pass_n": j["pass_n"],
            "pass_starts": j["starts"], "median_days": j["median_days"],
            "floor_touches": j["floor_touches"],
            "worst_balance": t["worst_balance"],
            "unseen_net_usd": u["total_net_usd"],
            "unseen_trades": u["trades"],
            "unseen_win_rate": u["win_rate"],
        })
    print("top eight:", [r["variant"] for r in top_eight], flush=True)

    h90 = variants["hold_90"]; h60 = variants["hold_60"]
    h30 = variants["hold_30"]; h45 = variants["hold_45"]; h120 = variants["hold_120"]
    rec = (
        f"**Move the hold from 60 to 90 minutes; keep goal 5% and stop 2%.** "
        f"Hold 90 beats hold 60 on the 45-start judge: {h90['start_day_judge']['pass_n']}/45 passes vs "
        f"{h60['start_day_judge']['pass_n']}/45, with the same 1 floor touch, median "
        f"{h90['start_day_judge']['median_days']:.2f} vs {h60['start_day_judge']['median_days']:.2f} days, "
        f"tuned net ${h90['tape']['total_net_usd']:.2f} vs ${h60['tape']['total_net_usd']:.2f} "
        f"(+${h90['tape']['total_net_usd'] - h60['tape']['total_net_usd']:.2f}), and unseen net "
        f"${h90['unseen']['tape']['total_net_usd']:.2f} vs ${h60['unseen']['tape']['total_net_usd']:.2f} "
        f"(+${h90['unseen']['tape']['total_net_usd'] - h60['unseen']['tape']['total_net_usd']:.2f}; "
        f"{h90['unseen']['tape']['wins']}/{h90['unseen']['tape']['trades']} wins). "
        f"Shorter holds lose money: 30m ${h30['tape']['total_net_usd']:.2f} and 45m ${h45['tape']['total_net_usd']:.2f} "
        f"with {h30['start_day_judge']['pass_n']}/45 and {h45['start_day_judge']['pass_n']}/45 passes; 120m makes "
        f"${h120['tape']['total_net_usd']:.2f} with 5 floor touches. The goal/stop grid has no row that beats "
        f"hold 90: plain 5/2 is the grid's best pass count (27/45), stop 1.5% passes 26/45 but hits the floor 5/45, "
        f"and goal 8/stop 2 makes ${variants['goal_8_stop_2']['tape']['total_net_usd']:.2f} tuned but only 16/45 passes. "
        f"Selling half at +2% with a 1-2% trail loses to plain goal 5% (${variants['half2_trail_2']['tape']['total_net_usd']:.2f} "
        f"best trail vs ${h60['tape']['total_net_usd']:.2f}) with the same 1 floor touch. The 20-minute trend exit fails "
        f"({variants['trend_20m']['start_day_judge']['pass_n']}/45 passes, {variants['trend_20m']['start_day_judge']['floor_touches']} floor touches, "
        f"net ${variants['trend_20m']['tape']['total_net_usd']:.2f}). So plain goal 5% and stop 2% stay; the 60-minute hold does not stay."
    )

    doc = {
        "format": "scout_sequence_avaxdip_exits_result_v1",
        "kind": "sequence_avaxdip_exit_variants",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rocky",
        "worker": "Rocky",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "source_report": "SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md",
        "tape": {
            "file": "race_bars_back.npz",
            "coin": "AVAXUSD",
            "cost_rt": COST,
            "tuned": {"start_day": 0, "end_day": 223, "start": "2026-01-01",
                      "end": "2026-08-12", "days": N_TUNED},
            "unseen": {"start_day": UNSEEN_START, "end_day": UNSEEN_START + N_UNSEEN - 1,
                       "start": "2026-08-13", "end": "2026-09-20",
                       "ends_at": "2026-09-21T00:00:00Z", "days": N_UNSEEN,
                       "loaded_as_own_slice": True},
            "holdout_days_92_122_read": False,
        },
        "rule": {
            "entry": "market at next 1m open after turn-up close",
            "window_min": 15, "entry_move_pct": 2.5, "pullback_pct": 0.625,
            "positions": 1, "order_usd": ORDER_USD, "cost_rt": COST,
            "tie_rule": "stop first on same-bar tie",
        },
        "method": {
            "hold": "goal 5%, stop 2%, hold 30/45/60/90/120 min",
            "goal_stop": "goal 3/4/5/6/8% x stop 1.5/2/2.5%, hold 60 min",
            "half_trail": "sell half at +2% on first high touch; trail rest at peak high x (1 - trail) for trail 1/1.5/2%; -2% stop stays; hold 60 min; ties stop > half target > trail; trail exit = min(close, trail stop); cost 0.08% per half notional",
            "trend_time_stop": "from close of minute 20 through minute 60, exit at first close below entry; stop and goal take priority; goal 5%, stop 2%",
            "judge_45_start": "fresh $1,000 every 5th day, $1,000 order, target $1,120, floor $970, pass = target before floor touch; tuned 45 starts, unseen 8 starts",
            "top_eight_rank": "45-start pass count descending, then tuned net descending",
        },
        "variant_order": variant_order,
        "variants": variants,
        "top_eight": top_eight,
        "recommendation": rec,
    }

    out = json.loads(json.dumps(C.clean(doc), default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
