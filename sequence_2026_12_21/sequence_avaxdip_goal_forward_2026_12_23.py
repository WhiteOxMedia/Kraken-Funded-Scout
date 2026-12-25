"""AVAXUSD dip: goal 12% vs goal 5% on the freshest 39 days (Rocky).

Paper only.  No live rule, book, console field or bot changed.  sent:false.
No book started.

Question: the exit study (ad2789b) kept goal 12% over goal 5% on the tuned
224-day tape (+$25.01, same 31/45 passes, same 32 trades, same worst
balance).  Does that gain hold on days 224..262, the last unseen 39 days?
Anthony has no bars past day 262 yet, so this is the freshest check there is.

Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the
low, entry at the next 1m open (the push price), one position, full $1,000
order, stop 2%, hold 90 minutes, stop wins same-minute ties.  Goal is the
only setting that changes:
  goal_5  : goal 5%  (the current h90 rule)
  goal_12 : goal 12% (the candidate from ad2789b)
  goal_3  : goal 3%  (one new variant, one setting changed, section 3)

Tapes:
  tuned  = days 0..223 of race_bars_back.npz (2026-01-01..2026-08-12).
           Holdout days 92..122 are masked to NaN/invalid before any use
           and are never read.  Start set: days 0..220 every 5 (45 starts).
  unseen = days 224..262 (2026-08-13..2026-09-20, 39 days), loaded again as
           its own slice, the same slice the earlier h90 forward check
           (ed15a81) used.  Start set: slice days 0..35 every 5 (8 starts).
           39 days is shorter than the 70-90 day median pass time, so no
           unseen start can reach $1,120; unseen is a net, drawdown and
           exit check.

Contest path: fresh $1,000 on each start day, target $1,120 (+12%), floor
$970 (-3%), pass = target before any floor touch.  Floor is checked on the
marked book at entry (worst open mark) and on the realised balance after
each close; target is checked on the realised balance after a close.

Cost: Funded real fee model (sandbox/fees.py): 0.04% a side (0.08% round
trip = $0.80 on $1,000), no commission.  Same as the exit study.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_exit_study_2026_12_23 as E
import sequence_avaxdip_tiers_2026_12_21 as S

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_goal_forward_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_GOAL_FORWARD_ROCKY_REPORT.md"

N_TUNED = E.N_TUNED
HOLD0, HOLD1 = E.HOLD0, E.HOLD1
N_UNSEEN = 39
UNSEEN_START = 224
START_STEP = 5
DT_TUNED = E.DT0
DT_UNSEEN = datetime(2026, 8, 13, tzinfo=timezone.utc)

TAPE_INFO = {
    "tuned": {
        "key": "tuned", "name": "Tuned 224 days (days 0..223)",
        "start_day": 0, "days": N_TUNED, "step_days": START_STEP,
        "first_date": "2026-01-01", "last_date": "2026-08-12",
        "holdout": "days 92..122 masked",
        "dt0": DT_TUNED,
    },
    "unseen": {
        "key": "unseen", "name": "Unseen 39 days (days 224..262)",
        "start_day": UNSEEN_START, "days": N_UNSEEN, "step_days": START_STEP,
        "first_date": "2026-08-13", "last_date": "2026-09-20",
        "holdout": "none (slice after the holdout)",
        "dt0": DT_UNSEEN,
    },
}

SPECS = [
    dict(key="goal_5", label="Goal 5% (current h90 rule): goal 5%, stop 2%, hold 90m",
         kind="plain", goal=5.0, stop=2.0, hold=90),
    dict(key="goal_12", label="Goal 12% (candidate from ad2789b): goal 12%, stop 2%, hold 90m",
         kind="plain", goal=12.0, stop=2.0, hold=90),
    dict(key="goal_3", label="New variant: goal 3%, stop 2%, hold 90m",
         kind="plain", goal=3.0, stop=2.0, hold=90),
]
SCAN_GOALS = (2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 8.0, 12.0)
KEY = {g: f"goal_{g:g}" for g in SCAN_GOALS}


def _spec(goal):
    return dict(key=KEY[goal], label=f"Goal {goal:g}%, stop 2%, hold 90m",
                kind="plain", goal=goal, stop=2.0, hold=90)


def _date(dt0, day):
    return (dt0 + timedelta(days=int(day))).strftime("%Y-%m-%d")


def _iso(dt0, bar):
    return (dt0 + timedelta(minutes=int(bar))).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_slice(start_day, days):
    z = np.load(str(E.TAPE))
    i0 = start_day * 1440
    i1 = (start_day + days) * 1440
    a = {k: np.asarray(z[f"AVAXUSD_{k}"][i0:i1], dtype=np.float64)
         for k in ("O", "H", "L", "C", "V")}
    ok = np.asarray(z["AVAXUSD_OK"][i0:i1]).astype(bool)
    a["OK"] = ok
    a["valid"] = (ok & np.isfinite(a["C"]) & (a["C"] > 0)
                  & np.isfinite(a["O"]) & (a["O"] > 0)
                  & np.isfinite(a["H"]) & (a["H"] > 0)
                  & np.isfinite(a["L"]) & (a["L"] > 0))
    return a


def select_seq_strict(raw, start_min=0):
    """One position, strict: skip a signal while a trade is open, and also when
    its entry bar is the same 1m bar the last trade closed on.  The exit happens
    inside that bar (after its open), so a new entry at that bar's open cannot
    happen.  E.select_seq (earlier studies) allowed the same-bar entry."""
    out = []
    last_exit = None
    for t in raw:
        if t["entry_minute"] < start_min:
            continue
        if last_exit is not None and t["entry_minute"] <= last_exit:
            continue
        out.append(t)
        last_exit = t["exit_minute"]
    return out


def judge(raw, start_days):
    """Contest walk from a fresh $1,000 on each start day (same walk as E.judge45)."""
    rows = []
    for s in start_days:
        sm = int(s) * 1440
        seq = select_seq_strict(raw, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False, "days": None,
                         "worst_balance": E.START_BAL, "final_balance": E.START_BAL,
                         "floor_touch": None, "trades_executed": 0,
                         "result": "FAIL_no_trades"})
            continue
        w = E.walk(seq)
        days = None
        if w["pass"]:
            days = round((w["pass_minute"] - sm) / 1440.0, 4)
        elif w["floor"]:
            tm = w["floor"].get("exit_minute", w["floor"].get("entry_minute"))
            days = round((tm - sm) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s), "pass": bool(w["pass"]),
            "result": "PASS" if w["pass"] else
                      ("FAIL_floor" if w["floor"] else "FAIL_no_target"),
            "days": days, "worst_balance": round(w["worst"], 4),
            "final_balance": round(w["final"], 4),
            "floor_touch": w["floor"],
            "trades_executed": len(w["trades"]),
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    return {
        "starts": len(rows), "step_days": START_STEP,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": sum(1 for r in rows if r["floor_touch"] is not None),
        "no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
        "min_worst_balance": round(min(r["worst_balance"] for r in rows), 2),
        "per_start": rows,
    }


def tape_stats(raw, dt0):
    seq = select_seq_strict(raw, 0)
    w = E.walk(seq, target=1e18, floor=-1e18)
    rows = w["trades"]
    pnls = [r["pnl_usd"] for r in rows]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    oc = collections.Counter(r["outcome"] for r in rows)
    detail = []
    for i, r in enumerate(rows):
        detail.append({
            "trade_no": i + 1,
            "entry_date": _date(dt0, r["entry_day"]),
            "entry_day": int(r["entry_day"]),
            "entry_iso": _iso(dt0, r["entry_minute"]),
            "entry_px": round(float(r["entry_px"]), 6),
            "max_high_pct": round(float(r["mfe_pct"]), 4) if r.get("mfe_pct") is not None else None,
            "exit_date": _date(dt0, r["exit_day"]),
            "exit_day": int(r["exit_day"]),
            "exit_iso": _iso(dt0, r["exit_minute"]),
            "exit_px": round(float(r["exit_base_px"]), 6),
            "outcome": r["outcome"],
            "net_pct": round(float(r["net_pct_base"]), 4),
            "worst_pct": round(float(r["worst_base_pct"]), 4),
            "fee_usd": round(float(r["fee_usd"]), 4),
            "pnl_usd": round(float(r["pnl_usd"]), 4),
            "balance_before": round(float(r["balance_before"]), 4),
            "worst_mark_usd": round(float(r["worst_mark_usd"]), 4),
            "balance_after": round(float(r["balance_after"]), 4),
        })
    return {
        "trades": len(rows),
        "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / len(rows), 4) if rows else 0.0,
        "total_net_usd": round(sum(pnls), 2),
        "avg_win_usd": round(float(np.mean(wins)), 2) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean(losses)), 2) if losses else 0.0,
        "biggest_win_usd": round(float(max(wins)), 2) if wins else 0.0,
        "biggest_loss_usd": round(float(min(losses)), 2) if losses else 0.0,
        "final_balance": round(w["final"], 4),
        "worst_balance": round(w["worst"], 4),
        "outcomes": dict(oc),
        "fees_paid_usd": round(sum(r["fee_usd"] for r in rows), 2),
        "trades_list": detail,
    }


def evaluate(a, et, spec, start_days, dt0):
    raw = E.build_raw(a, et, spec)
    n = len(a["C"])
    hold = int(spec["hold"])
    for t in raw:
        te = t["entry_minute"]
        px = float(a["O"][te])
        idx0 = te + 1
        idx1 = min(idx0 + hold, n)
        t["mfe_pct"] = ((float(np.max(a["H"][idx0:idx1])) / px - 1.0) * 100.0
                        if idx1 > idx0 else None)
    return {"label": spec["label"],
            "spec": {k: v for k, v in spec.items() if k != "label"},
            "tape": tape_stats(raw, dt0), "judge": judge(raw, start_days),
            "raw_key": [(t["entry_minute"], t["exit_minute"], t["outcome"],
                         round(t["net_pct_base"], 6)) for t in raw]}


def outcome_text(oc):
    order = ["stop", "goal", "time"]
    keys = [k for k in order if k in oc] + [k for k in oc if k not in order]
    return " / ".join(f"{k} {oc[k]}" for k in keys) or "-"


def usd_signed(x):
    return ("-$" if x < 0 else "+$") + f"{abs(x):,.2f}"


def main():
    t0 = time.time()
    a_t = E.load_tape()
    et_t = E.gen_signals(a_t)
    a_u = load_slice(UNSEEN_START, N_UNSEEN)
    et_u, _ = S.gen_signals(a_u, 15, 0.025, 0.25, N_UNSEEN * 1440, 1)
    et_u = [int(x) for x in et_u]
    starts_t = list(range(0, N_TUNED, START_STEP))
    starts_u = list(range(0, N_UNSEEN, START_STEP))
    print(f"tuned signals: {len(et_t)}; starts: {len(starts_t)}", flush=True)
    print(f"unseen signals: {len(et_u)} on days "
          f"{sorted(set(t // 1440 for t in et_u))}; starts: {len(starts_u)}", flush=True)

    V = {"tuned": {}, "unseen": {}}
    for tape, a, et, starts, dt0 in (
            ("tuned", a_t, et_t, starts_t, DT_TUNED),
            ("unseen", a_u, et_u, starts_u, DT_UNSEEN)):
        for spec in SPECS:
            r = evaluate(a, et, spec, starts, dt0)
            V[tape][spec["key"]] = r
            t = r["tape"]; j = r["judge"]
            print(f"{tape:6s} {spec['key']:8s} pass {j['pass_n']:2d}/{j['starts']} "
                  f"med={j['median_days']} net={t['total_net_usd']:7.2f} "
                  f"tr={t['trades']:2d} worst={t['worst_balance']:7.2f} "
                  f"floors={j['floor_touches']} | {outcome_text(t['outcomes'])}",
                  flush=True)

    # Cross-checks against the exit study (ad2789b) and the earlier h90 unseen row (ed15a81).
    t5 = V["tuned"]["goal_5"]; t5t = t5["tape"]; t5j = t5["judge"]
    assert t5j["pass_n"] == 31 and t5j["starts"] == 45 and abs(t5j["median_days"] - 76.25) < 0.01, t5j
    assert abs(t5t["total_net_usd"] - 309.28) < 0.05 and t5t["trades"] == 32, t5t
    assert abs(t5t["worst_balance"] - 996.80) < 0.01 and t5j["floor_touches"] == 1, t5t
    assert t5t["outcomes"] == {"stop": 5, "goal": 3, "time": 24}, t5t["outcomes"]
    t12 = V["tuned"]["goal_12"]; t12t = t12["tape"]; t12j = t12["judge"]
    assert t12j["pass_n"] == 31 and abs(t12j["median_days"] - 46.25) < 0.01, t12j
    assert abs(t12t["total_net_usd"] - 334.29) < 0.05 and t12t["trades"] == 32, t12t
    assert abs(t12t["worst_balance"] - 996.80) < 0.01 and t12j["floor_touches"] == 1, t12t
    assert t12t["outcomes"] == {"stop": 5, "time": 27}, t12t["outcomes"]
    u5 = V["unseen"]["goal_5"]; u5t = u5["tape"]; u5j = u5["judge"]
    assert abs(u5t["total_net_usd"] - 56.53) < 0.05 and u5t["trades"] == 8, u5t
    assert u5t["outcomes"] == {"time": 6, "stop": 2}, u5t["outcomes"]
    assert abs(u5t["worst_balance"] - 992.76) < 0.01, u5t["worst_balance"]
    assert u5j["starts"] == 8 and u5j["pass_n"] == 0 and u5j["floor_touches"] == 0, u5j
    assert u5t["wins"] == 4, u5t["wins"]
    u12 = V["unseen"]["goal_12"]; u12t = u12["tape"]; u12j = u12["judge"]
    assert u12["raw_key"] == u5["raw_key"], "goal 12 and goal 5 must match on unseen"
    assert abs(u12t["total_net_usd"] - u5t["total_net_usd"]) < 1e-9
    for k in ("trades", "worst_balance", "outcomes", "wins"):
        assert u12t[k] == u5t[k], (k, u12t[k], u5t[k])
    assert u12j["pass_n"] == u5j["pass_n"] and u12j["floor_touches"] == u5j["floor_touches"]
    hold_masks = set()
    for tape, a, et in (("tuned", a_t, et_t), ("unseen", a_u, et_u)):
        base = UNSEEN_START if tape == "unseen" else 0
        for k in V[tape]:
            for tr in V[tape][k]["tape"]["trades_list"]:
                ed = base + tr["entry_day"]; xd = base + tr["exit_day"]
                if tape == "tuned":
                    assert not (HOLD0 <= ed < HOLD1), (tape, k, tr)
                    assert not (HOLD0 <= xd < HOLD1), (tape, k, tr)
                else:
                    assert 224 <= ed <= 262 and 224 <= xd <= 262, (tape, k, tr)
                    hold_masks.add((ed, xd))
    assert all(not (HOLD0 <= te // 1440 < HOLD1) for te in et_t)
    assert all(0 <= t // 1440 < N_UNSEEN for t in et_u)

    # Strict one-position check: no entry on the exit bar of the last trade.
    for tape, a, et, starts in (("tuned", a_t, et_t, starts_t), ("unseen", a_u, et_u, starts_u)):
        for spec in SPECS:
            seq = select_seq_strict(E.build_raw(a, et, spec), 0)
            for a1, a2 in zip(seq, seq[1:]):
                assert a2["entry_minute"] > a1["exit_minute"], (tape, spec["key"], a1, a2)
    # The loose rule (entry on the exit bar allowed) only changes one row in the whole scan.
    diff_rows = []
    for tape, a, et in (("tuned", a_t, et_t), ("unseen", a_u, et_u)):
        for g in SCAN_GOALS:
            raw = E.build_raw(a, et, _spec(g))
            nl = len(E.select_seq(raw, 0)); ns = len(select_seq_strict(raw, 0))
            if nl != ns:
                diff_rows.append((tape, g, nl, ns))
    assert diff_rows == [("unseen", 3.0, 10, 9)], diff_rows
    lo_raw = E.build_raw(a_u, et_u, _spec(3.0))
    lw = E.walk(E.select_seq(lo_raw, 0), target=1e18, floor=-1e18)
    loose = {"net_usd": round(sum(r["pnl_usd"] for r in lw["trades"]), 2),
             "trades": len(lw["trades"]),
             "outcomes": dict(collections.Counter(r["outcome"] for r in lw["trades"])),
             "overlap_trade_pnl_usd": round(min(r["pnl_usd"] for r in lw["trades"]), 2)}
    assert abs(loose["net_usd"] - 71.49) < 0.05 and loose["trades"] == 10, loose
    print("cross-checks OK; loose vs strict differs only on:", diff_rows,
          "loose unseen goal 3%:", loose, flush=True)

    # Short goal scan, only to choose the one new variant and show it is not cherry-picked.
    scan = []
    for g in SCAN_GOALS:
        spec = _spec(g)
        rt = evaluate(a_t, et_t, spec, starts_t, DT_TUNED)
        ru = evaluate(a_u, et_u, spec, starts_u, DT_UNSEEN)
        scan.append({
            "goal_pct": g, "key": spec["key"],
            "tuned": {"passes": rt["judge"]["pass_n"], "starts": rt["judge"]["starts"],
                      "median_days": rt["judge"]["median_days"],
                      "net_usd": rt["tape"]["total_net_usd"], "trades": rt["tape"]["trades"],
                      "worst_balance": rt["tape"]["worst_balance"],
                      "floor_touches": rt["judge"]["floor_touches"],
                      "outcomes": rt["tape"]["outcomes"]},
            "unseen": {"passes": ru["judge"]["pass_n"], "starts": ru["judge"]["starts"],
                       "median_days": ru["judge"]["median_days"],
                       "net_usd": ru["tape"]["total_net_usd"], "trades": ru["tape"]["trades"],
                       "worst_balance": ru["tape"]["worst_balance"],
                       "floor_touches": ru["judge"]["floor_touches"],
                       "outcomes": ru["tape"]["outcomes"]},
        })
    print("goal scan rows:", len(scan), flush=True)

    base_t = t5t["total_net_usd"]; base_u = u5t["total_net_usd"]
    g12_dt = t12t["total_net_usd"] - base_t
    g12_du = u12t["total_net_usd"] - base_u
    g3 = V["tuned"]["goal_3"]; g3t = g3["tape"]; g3j = g3["judge"]
    g3u = V["unseen"]["goal_3"]; g3ut = g3u["tape"]; g3uj = g3u["judge"]
    g3_dt = g3t["total_net_usd"] - base_t
    g3_du = g3ut["total_net_usd"] - base_u

    # One-line judge.
    judge_line = (
        "No: goal 12% does not hold on days 224 to 262. "
        "Its gain comes only from the tuned days. "
        f"On unseen days goal 12% and goal 5% give the exact same {u5t['trades']} trades "
        f"and the same net {usd_signed(u5t['total_net_usd'])}, worst balance "
        f"${u5t['worst_balance']:,.2f}, {u5j['floor_touches']} floor touches, "
        f"{u5j['pass_n']}/{u5j['starts']} passes, exits {outcome_text(u5t['outcomes'])}, "
        "because no unseen trade reached even +5%.")
    top_mfe = max(t["max_high_pct"] for t in u5t["trades_list"])
    top_net = max(t["net_pct"] for t in u5t["trades_list"])
    reached3 = sum(1 for t in u5t["trades_list"] if t["max_high_pct"] is not None
                   and t["max_high_pct"] >= 3.0)

    why = (
        "Change the goal from 12% to 3%. The stop (2%) and the hold (90 minutes) stay, "
        "and trailing, the ladder and longer holds are not retested, so the goal is the "
        "only setting that can move these two tapes. On the unseen slice the goal never "
        f"fired at 5% or 12%: the top trade closed at +{top_net:.2f}% after 90 minutes and "
        f"the top high was +{top_mfe:.2f}%. A 3% goal is under the high of the "
        f"{reached3} unseen trades that reached 3% or more, so it tests whether taking "
        "profit at a level this slice reaches beats letting the trade run to 90 minutes.")
    g3_verdict = (
        f"Mixed, do not keep. On unseen days goal 3% makes {usd_signed(g3ut['total_net_usd'])} "
        f"vs {usd_signed(base_u)} for goal 5% ({usd_signed(g3_du)}) on {g3ut['trades']} trades "
        f"vs {u5t['trades']}, still {g3uj['pass_n']}/{g3uj['starts']} passes and "
        f"{g3uj['floor_touches']} floor touches, exits {outcome_text(g3ut['outcomes'])}. "
        f"But on the tuned 224 days it makes {usd_signed(g3t['total_net_usd'])} vs "
        f"{usd_signed(base_t)} ({usd_signed(g3_dt)}) with the same {g3j['pass_n']}/45 passes "
        f"and {g3j['floor_touches']} floor touch, and passes later (median {g3j['median_days']:.2f} "
        f"vs {t5j['median_days']:.2f} days). The unseen gain (${g3_du:.2f} on 39 days, 9 trades) "
        f"is about the size of the tuned loss (${abs(g3_dt):.2f} on 224 days, 32 trades), so it "
        "does not carry the rule. Goal 12% stays the candidate; no goal change is proven on fresh days.")

    table = []
    for tape in ("tuned", "unseen"):
        for spec in SPECS:
            r = V[tape][spec["key"]]
            t = r["tape"]; j = r["judge"]
            table.append({
                "tape": tape, "tape_name": TAPE_INFO[tape]["name"],
                "key": spec["key"], "goal_pct": spec["goal"],
                "passes": j["pass_n"], "starts": j["starts"],
                "median_days": j["median_days"],
                "net_usd": t["total_net_usd"], "trades": t["trades"],
                "worst_balance": t["worst_balance"],
                "floor_touches": j["floor_touches"],
                "outcomes": t["outcomes"],
            })

    limits = [
        "The unseen slice is 39 days and allows 8 starts (slice days 0..35 every 5). "
        "It is shorter than the 70-90 day median pass time, so no unseen start can reach "
        "$1,120 and every unseen row is 0/8 passes. Read unseen as a net, drawdown and exit check.",
        "The unseen slice holds 12 raw signals and 8-10 trades. One trade moves the unseen "
        "net by $20-$50, so the unseen numbers are small-sample.",
        "Days 224..262 are not fresh to the project: they were scored once in the exit sweep "
        "(ed15a81, h90 unseen row +$56.53, 4/8 wins) and once in the size study (b6bef5b). "
        "The goal 5% row here matches that earlier h90 unseen row. Goal 12% was chosen on the "
        "tuned days, so its unseen row is a true first look, but the tuned tape still drives the pick.",
        "Days 224..262 are not part of the tuned tape and were never used to choose the entry, "
        "stop or hold. Holdout days 92..122 stay masked in the tuned tape and no trade touches them.",
        "The new variant goal 3% was picked from a short goal scan (appendix: goals 2.5% to 12% "
        "on both tapes) because 3% gave the best unseen net. It was chosen with the unseen slice "
        "visible, so its unseen gain is in-sample and must not be trusted. Its tuned loss is the "
        "cleaner number.",
        "One position, strict: a new signal is skipped while a trade is open, and also when its "
        "entry bar is the same 1m bar the last trade closed on. The exit happens inside that bar, "
        "after its open, so a new entry at that bar's open cannot happen. The earlier exit studies "
        "(ed15a81, b6bef5b, ad2789b) let a new entry use the exit bar. On the goal 5% and goal 12% "
        "rows of both tapes this never happens, so those rows match earlier results. In the whole "
        f"goal scan it happens once: unseen goal 3%, where the extra entry is a -$20.80 stop. The "
        f"loose rule gives {usd_signed(loose['net_usd'])} on {loose['trades']} trades; the strict "
        f"rule gives {usd_signed(g3ut['total_net_usd'])} on {g3ut['trades']} trades.",
        "Cost: sandbox/fees.py Funded path, 0.04% a side (0.08% round trip = $0.80 on $1,000), "
        "no commission, same as ad2789b.",
        "1m OHLC bars cannot show the order inside a minute. The 2% stop wins a same-minute tie "
        "with the goal; a time exit sells at the last hold bar's close. Max high % is the highest "
        "bar high in the hold window, a guide to what the trade touched, not a fill.",
        "Simulation only on 1m bars. No live rule, book, bot, console, active_setting or phone "
        "push change. The live book stays on goal 5% / stop 2% / hold 90m until fresh bars prove a change.",
    ]

    doc = {
        "study": "AVAX dip goal forward check: goal 12% vs goal 5% on tuned 224 days and unseen 39 days, plus one new variant (goal 3%)",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "sandbox-results", "worker": "Rocky", "paper_only": True,
        "sent": False, "live_changed": False,
        "rule": {
            "market": "AVAX/USD", "bars": "1m",
            "entry": "15-minute drop 2.5%, turn up 0.625% from the low, entry at next 1m open",
            "order_usd": E.ORDER, "positions": 1,
            "stop_pct": 2.0, "hold_min": 90,
            "goals_pct": {"goal_5": 5.0, "goal_12": 12.0, "goal_3": 3.0},
            "target_bal": E.TARGET_BAL, "floor_bal": E.FLOOR_BAL,
            "start_step_days": START_STEP,
        },
        "cost": {"model": "sandbox/fees.py Funded path", "per_side_pct": 0.04,
                 "round_trip_pct": 0.08, "commission": 0.0},
        "tapes": {k: {kk: (vv.isoformat() if kk == "dt0" else vv)
                      for kk, vv in info.items()} for k, info in TAPE_INFO.items()},
        "counts": {"tuned_signals": len(et_t), "unseen_signals": len(et_u),
                   "tuned_starts": len(starts_t), "unseen_starts": len(starts_u),
                   "unseen_signal_days": sorted(set(t // 1440 for t in et_u))},
        "table": table,
        "judge": {
            "holds_on_unseen": False,
            "goal_12_minus_goal_5_tuned_usd": round(g12_dt, 2),
            "goal_12_minus_goal_5_unseen_usd": round(g12_du, 2),
            "identical_on_unseen": True,
            "line": judge_line,
            "unseen_top_trade_net_pct": top_net,
            "unseen_top_high_pct": round(top_mfe, 4),
        },
        "new_variant": {
            "key": "goal_3", "changed": "goal 12% -> 3%", "why": why,
            "tuned": {"passes": g3j["pass_n"], "starts": g3j["starts"],
                      "median_days": g3j["median_days"], "net_usd": g3t["total_net_usd"],
                      "trades": g3t["trades"], "worst_balance": g3t["worst_balance"],
                      "floor_touches": g3j["floor_touches"], "outcomes": g3t["outcomes"],
                      "delta_net_usd_vs_goal_5": round(g3_dt, 2)},
            "unseen": {"passes": g3uj["pass_n"], "starts": g3uj["starts"],
                       "median_days": g3uj["median_days"], "net_usd": g3ut["total_net_usd"],
                       "trades": g3ut["trades"], "worst_balance": g3ut["worst_balance"],
                       "floor_touches": g3uj["floor_touches"], "outcomes": g3ut["outcomes"],
                       "delta_net_usd_vs_goal_5": round(g3_du, 2)},
            "verdict": g3_verdict,
        },
        "variants": {tape: {k: {kk: vv for kk, vv in r.items() if kk != "raw_key"}
                            for k, r in V[tape].items()} for tape in V},
        "sequencing": {
            "rule": "strict one position: no new entry on the same 1m bar the last trade closed on",
            "differing_rows": [{"tape": d[0], "goal_pct": d[1], "loose_trades": d[2], "strict_trades": d[3]}
                               for d in diff_rows],
            "loose_unseen_goal_3": loose,
            "strict_unseen_goal_3": {"net_usd": g3ut["total_net_usd"], "trades": g3ut["trades"],
                                      "outcomes": g3ut["outcomes"]},
        },
        "goal_scan": scan,
        "limits": limits,
        "verdict_text": judge_line + " " + g3_verdict,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print("keep plain:", judge_line)
    print("new variant:", g3_verdict)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"elapsed {time.time() - t0:.2f}")


def build_report(doc):
    L = []
    A = L.append
    A("# AVAXUSD dip — goal 12% vs goal 5% on the freshest 39 days (Rocky)")
    A("")
    A(f"- Created: {doc['created_utc']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. "
      "No live rule, book, console field or bot changed. No book started.")
    A("- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, "
      "entry at the next 1m open (the push price), one position, full $1,000 order, "
      "stop 2%, hold 90 minutes, stop wins same-minute ties. The goal is the only "
      "setting that changes: 5% (the current h90 rule), 12% (the candidate from "
      "`ad2789b`), and 3% (one new variant, section 3).")
    A("- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days); holdout days "
      "92..122 are masked to NaN/invalid before any use and are never read. Unseen = "
      "days 224..262 (2026-08-13..2026-09-20, 39 days), loaded again as its own slice, "
      "the same slice the earlier h90 forward check (`ed15a81`) used.")
    A("- Start sets: fresh $1,000 on every 5th day. Tuned = days 0..220, 45 starts. "
      "Unseen = slice days 0..35, 8 starts. A 39-day slice is shorter than the 70-90 day "
      "median pass time, so no unseen start can reach $1,120; use unseen as a net, "
      "drawdown and exit check.")
    A("- Contest path: target $1,120 (+12%), floor $970 (-3%), pass = target before a "
      "floor touch. Floor is checked on the marked book at entry and on the realised "
      "balance after each close; target is checked on the realised balance after a close.")
    A("- Cost: Funded real fee model (`sandbox/fees.py`): 0.04% a side (0.08% round trip "
      "= $0.80 on $1,000), no commission. Same as the exit study (`ad2789b`).")
    A("")
    A("## 1. Both tapes in one table")
    A("")
    A("| Tape | Goal | Passes | Median days | Net $ | Trades | Worst balance $ | Floor touches | Exits |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---|")
    for r in doc["table"]:
        med = "-" if r["median_days"] is None else f"{r['median_days']:.2f}"
        A(f"| {r['tape_name']} | {r['goal_pct']:g}% | {r['passes']}/{r['starts']} | {med} | "
          f"{usd_signed(r['net_usd'])} | {r['trades']} | {r['worst_balance']:,.2f} | "
          f"{r['floor_touches']} | {outcome_text(r['outcomes'])} |")
    A("")
    A("- Net $ is the full-tape walk from $1,000 on day 0 of that tape (one position, no "
      "target or floor stop): the sum of trade PnL after cost. Worst balance is the lowest "
      "marked balance of that walk. Passes, median days and floor touches come from the "
      "start-set judge for that tape; median days is the median only over passes, so it is "
      "`-` when no start passes.")
    A("- Tuned goal 5% and goal 12% rows match the exit study (`ad2789b`). Unseen goal 5% "
      "matches the earlier h90 unseen row (`ed15a81`: net $56.53, 4/8 wins).")
    A("")
    A("## 2. Judge")
    A("")
    A(f"- **{doc['judge']['line']}**")
    A(f"- On unseen days the top trade closed at +{doc['judge']['unseen_top_trade_net_pct']:.2f}% "
      f"after 90 minutes; the top bar high was +{doc['judge']['unseen_top_high_pct']:.2f}%. "
      f"Goal 12% and goal 5% match on every unseen trade (same entry, exit, outcome and net). "
      f"Goal 12% shows {usd_signed(doc['judge']['goal_12_minus_goal_5_unseen_usd'])} vs goal 5% "
      f"on unseen days and {usd_signed(doc['judge']['goal_12_minus_goal_5_tuned_usd'])} on tuned days.")
    A("")
    A("## 3. One new variant: goal 3% (one setting changed)")
    A("")
    nv = doc["new_variant"]
    A(f"- **What changed and why:** {nv['why']}")
    A(f"- **Tuned 224 days (45 starts):** {nv['tuned']['passes']}/{nv['tuned']['starts']} passes, "
      f"median {nv['tuned']['median_days']:.2f} days, net {usd_signed(nv['tuned']['net_usd'])} "
      f"vs {usd_signed(next(r['net_usd'] for r in doc['table'] if r['tape'] == 'tuned' and r['key'] == 'goal_5'))} "
      f"({usd_signed(nv['tuned']['delta_net_usd_vs_goal_5'])}), {nv['tuned']['trades']} trades, "
      f"worst balance ${nv['tuned']['worst_balance']:,.2f}, {nv['tuned']['floor_touches']} floor touch, "
      f"exits {outcome_text(nv['tuned']['outcomes'])}.")
    A(f"- **Unseen 39 days (8 starts):** {nv['unseen']['passes']}/{nv['unseen']['starts']} passes, "
      f"median days -, net {usd_signed(nv['unseen']['net_usd'])} vs "
      f"{usd_signed(next(r['net_usd'] for r in doc['table'] if r['tape'] == 'unseen' and r['key'] == 'goal_5'))} "
      f"({usd_signed(nv['unseen']['delta_net_usd_vs_goal_5'])}), {nv['unseen']['trades']} trades, "
      f"worst balance ${nv['unseen']['worst_balance']:,.2f}, {nv['unseen']['floor_touches']} floor touch, "
      f"exits {outcome_text(nv['unseen']['outcomes'])}.")
    A(f"- **Verdict:** {nv['verdict']}")
    A("")
    A("## 4. Detail")
    A("")
    for tape in ("tuned", "unseen"):
        A(f"### {TAPE_INFO[tape]['name']}")
        A("")
        for key in ("goal_5", "goal_12", "goal_3"):
            r = doc["variants"][tape][key]
            t = r["tape"]; j = r["judge"]
            med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
            A(f"- `{key}` — passes {j['pass_n']}/{j['starts']}, median days {med}, net "
              f"{usd_signed(t['total_net_usd'])}, trades {t['trades']}, worst balance "
              f"${t['worst_balance']:,.2f}, floor touches {j['floor_touches']}, "
              f"min worst balance across starts ${j['min_worst_balance']:,.2f}, fees "
              f"${t['fees_paid_usd']:.2f}, win rate {100 * t['win_rate']:.1f}%, avg win "
              f"${t['avg_win_usd']:.2f}, biggest win ${t['biggest_win_usd']:.2f}. Exits: "
              f"{outcome_text(t['outcomes'])}.")
        A("")
    A("### Unseen trades (days 224..262, slice dates)")
    A("")
    A("Goal 5% and goal 12% have the same 8 trades:")
    A("")
    A("| # | Entry (UTC) | Exit (UTC) | Outcome | Net % | Max high % in hold | PnL $ |")
    A("|---:|---|---|---|---:|---:|---:|")
    for t in doc["variants"]["unseen"]["goal_5"]["tape"]["trades_list"]:
        mh = "-" if t["max_high_pct"] is None else f"{t['max_high_pct']:.2f}"
        A(f"| {t['trade_no']} | {t['entry_iso']} | {t['exit_iso']} | {t['outcome']} | "
          f"{t['net_pct']:.2f} | {mh} | {t['pnl_usd']:+.2f} |")
    A("")
    A(f"Goal 3% (new variant) has {len(doc['variants']['unseen']['goal_3']['tape']['trades_list'])} trades:")
    A("")
    A("| # | Entry (UTC) | Exit (UTC) | Outcome | Net % | Max high % in hold | PnL $ |")
    A("|---:|---|---|---|---:|---:|---:|")
    for t in doc["variants"]["unseen"]["goal_3"]["tape"]["trades_list"]:
        mh = "-" if t["max_high_pct"] is None else f"{t['max_high_pct']:.2f}"
        A(f"| {t['trade_no']} | {t['entry_iso']} | {t['exit_iso']} | {t['outcome']} | "
          f"{t['net_pct']:.2f} | {mh} | {t['pnl_usd']:+.2f} |")
    A("")
    A("## 5. Limits")
    A("")
    for x in doc["limits"]:
        A(f"- {x}")
    A("")
    A("## 6. Appendix — short goal scan (used only to choose the one new variant)")
    A("")
    A("| Goal % | Tuned passes /45 | Tuned net $ | Tuned exits | Unseen passes /8 | Unseen net $ | Unseen trades | Unseen exits |")
    A("|---:|---:|---:|---|---:|---:|---:|---|")
    for s in doc["goal_scan"]:
        st = s["tuned"]; su = s["unseen"]
        A(f"| {s['goal_pct']:g} | {st['passes']}/{st['starts']} | {usd_signed(st['net_usd'])} | "
          f"{outcome_text(st['outcomes'])} | {su['passes']}/{su['starts']} | "
          f"{usd_signed(su['net_usd'])} | {su['trades']} | {outcome_text(su['outcomes'])} |")
    A("")
    A("- The scan is not a set of new rules. It shows what the two tapes can and cannot see: "
      "every goal from 5% to 12% is identical on the unseen slice (no trade reached 5%), and "
      "only goals below 5% change unseen results. On tuned days no goal beats 12%. Goal 3% "
      f"was the best unseen row ({usd_signed(nv['unseen']['net_usd'])}), but it loses "
      f"${abs(nv['tuned']['delta_net_usd_vs_goal_5']):.2f} on tuned days and was chosen "
      "with unseen days visible.")
    A("")
    A("Files: `sweep_out/sequence_avaxdip_goal_forward_rocky.json`, "
      "`sequence_avaxdip_goal_forward_2026_12_23.py`, this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
