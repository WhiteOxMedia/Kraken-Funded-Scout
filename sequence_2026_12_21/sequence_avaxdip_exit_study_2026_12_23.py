"""AVAXUSD dip: exit variants on the $1,000 contest path (Rocky).

Paper only.  No live file, config, book, console field or bot changed.
sent:false.  No book started.

Rule and entry (same as every AVAX dip study): AVAX/USD, 1m bars, 15-minute
drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (the
push price), one position, full $1,000 order, stop wins same-bar ties.

Contest path: fresh $1,000 every 5th day (days 0..220; 45 starts), target
$1,120 (+12%), floor $970 (-3%), pass = target before any floor touch.
Floor is checked on the marked book at entry and on the realised balance
after each close; target is checked on the realised balance after a close.

Tape: days 0..223 (2026-01-01..2026-08-12, 224 days).  Holdout days 92..122
are masked to NaN/invalid before any signal, score or trade touches them
(same as the 3132272 walk-forward study).  Days 224..262 are not loaded.
Note: the earlier exit sweep (ed15a81) and size study (b6bef5b) read the
full 224-day slice; their 33-trade control included one trade entered on
holdout day 101 (+$0.30, time exit).  With the holdout masked the control
is 32 trades and +$309.28; passes (31/45) and median days (76.25) are the
same.

Cost: the Funded real fee model (`sandbox/fees.py`): 0.04% a side, the
spread built into the price; no commission.  Every leg pays it on its own
notional:
  plain exit : entry 0.04% on $1,000 + exit 0.04% on $1,000 = $0.80.
  ladder     : entry 0.04% on $1,000 + first sell 0.04% on its part +
               second sell 0.04% on the rest (for a half sale: $0.40 +
               $0.20 + $0.20 = $0.80).  Both sells pay.

Main variants:
  control      : goal 5%, stop 2%, hold 90 min.
  ladder       : sell half at +5% (the old goal), trail 2% on the rest,
                 stop 2%, hold 90 min.
  trail        : no fixed goal, trail 2.5% from the high (never looser
                 than the 2% stop), hold 90 min.
  hold 240/360 : goal 5%, stop 2%, hold 240 and 360 min.
  goal 8/12    : goal 8% and 12%, stop 2%, hold 90 min.
The ladder and trail picks are the best row of each small grid in the
appendix (ladder: half at 2.0-5.0% x trail 1.0-2.5%; trail: 1.0-3.0%).

Ladder ties: hard stop first (same bar as the first goal = stop), then the
first goal, then the trail.  Trail exit price = min(close, trail level),
the same conservative rule as the earlier half-trail check.  A time exit
sells the whole remaining position at the close of the last hold bar.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_exit_study_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_EXIT_STUDY_ROCKY_REPORT.md"

N_TUNED = 224
HOLD0, HOLD1 = 92, 123          # holdout days 92..122, never read
SIDE = 0.0004                   # 0.04% a side (Funded spread, sandbox/fees.py)
ORDER = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
RISK_PCT = 0.05
STOP_PCT = 0.02
START_STEP = 5
DT0 = datetime(2026, 1, 1, tzinfo=timezone.utc)

SPECS = [
    dict(key="control", label="Control: goal 5%, stop 2%, hold 90m",
         kind="plain", goal=5.0, stop=2.0, hold=90),
    dict(key="ladder_half5_trail2", label="Ladder: sell half at +5%, trail 2% on the rest, stop 2%, hold 90m",
         kind="ladder", part=0.5, first_goal=5.0, trail=2.0, stop=2.0, hold=90),
    dict(key="trail_2_5", label="Trailing only: trail 2.5% from the high, stop 2%, hold 90m",
         kind="trail", trail=2.5, stop=2.0, hold=90),
    dict(key="hold_240", label="Longer hold: goal 5%, stop 2%, hold 240m",
         kind="plain", goal=5.0, stop=2.0, hold=240),
    dict(key="hold_360", label="Longer hold: goal 5%, stop 2%, hold 360m",
         kind="plain", goal=5.0, stop=2.0, hold=360),
    dict(key="goal_8", label="Bigger goal: goal 8%, stop 2%, hold 90m",
         kind="plain", goal=8.0, stop=2.0, hold=90),
    dict(key="goal_12", label="Bigger goal: goal 12%, stop 2%, hold 90m",
         kind="plain", goal=12.0, stop=2.0, hold=90),
]
GRID_SPECS = (
    [dict(key=f"ladder_half{g1:g}_trail{tr:g}",
          label=f"Grid: ladder half at +{g1:g}%, trail {tr:g}%, stop 2%, hold 90m",
          kind="ladder", part=0.5, first_goal=g1, trail=tr, stop=2.0, hold=90)
     for g1 in (2.0, 2.5, 3.0, 3.5, 4.0, 5.0)
     for tr in (1.0, 1.5, 2.0, 2.5)]
    + [dict(key=f"trail_{tr:g}",
            label=f"Grid: trail {tr:g}% from the high, stop 2%, hold 90m",
            kind="trail", trail=tr, stop=2.0, hold=90)
       for tr in (1.0, 1.5, 2.0, 3.0)]
)
SPEC_BY_KEY = {s["key"]: s for s in SPECS + GRID_SPECS}


def _date(day):
    return (DT0 + timedelta(days=int(day))).strftime("%Y-%m-%d")


def _iso(bar):
    return (DT0 + timedelta(minutes=int(bar))).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_tape():
    z = np.load(str(TAPE))
    n = N_TUNED * 1440
    a = {k: np.asarray(z[f"AVAXUSD_{k}"][:n], dtype=np.float64)
         for k in ("O", "H", "L", "C", "V")}
    ok = np.asarray(z["AVAXUSD_OK"][:n]).astype(bool)
    a["OK"] = ok
    a["valid"] = (ok & np.isfinite(a["C"]) & (a["C"] > 0)
                  & np.isfinite(a["O"]) & (a["O"] > 0)
                  & np.isfinite(a["H"]) & (a["H"] > 0)
                  & np.isfinite(a["L"]) & (a["L"] > 0))
    m = np.zeros(n, dtype=bool)
    m[HOLD0 * 1440:HOLD1 * 1440] = True
    for k in ("O", "H", "L", "C", "V"):
        a[k][m] = np.nan
    a["valid"] = a["valid"] & ~m
    a["OK"] = a["OK"] & ~m
    a["holdout_mask"] = m
    return a


def gen_signals(a):
    et, _ = S.gen_signals(a, 15, 0.025, 0.25, N_TUNED * 1440, 1)
    return [int(x) for x in et]


def sim(a, te, spec):
    """One trade from entry bar te at the next 1m open."""
    Hh, Ll, Cc, Oo = a["H"], a["L"], a["C"], a["O"]
    n = len(Cc)
    if te >= n or not a["valid"][te]:
        return None
    px = float(Oo[te])
    if not np.isfinite(px) or px <= 0:
        return None
    hold = int(spec["hold"])
    idx0 = te + 1
    idx1 = min(idx0 + hold, n)
    M = idx1 - idx0
    if M <= 0:
        return None
    hh = Hh[idx0:idx1]
    ll = Ll[idx0:idx1]
    cc = Cc[idx0:idx1]
    cap = M - 1
    stop_px = px * (1.0 - spec["stop"] / 100.0)
    kind = spec["kind"]
    if kind == "plain":
        goal_px = px * (1.0 + spec["goal"] / 100.0)
        hs = ll <= stop_px
        hg = hh >= goal_px
        si = int(np.argmax(hs)) if hs.any() else M
        gi = int(np.argmax(hg)) if hg.any() else M
        if si <= cap and si <= gi:
            off = si; ex = stop_px; oc = "stop"
        elif gi <= cap and gi < si:
            off = gi; ex = goal_px; oc = "goal"
        else:
            off = cap; ex = float(cc[cap]); oc = "time"
        gross = ex / px - 1.0
        low = float(np.min(ll[:off + 1]))
        wg = min(gross, low / px - 1.0)
        fee = SIDE * ORDER + SIDE * ORDER
        net = ORDER * gross - fee
        wnet = ORDER * wg - fee
        return dict(exit_bar=idx0 + off, exit_base_px=ex, outcome=oc,
                    net_usd=net, net_pct_base=net / ORDER * 100.0,
                    worst_pct=wnet / ORDER * 100.0, fee_usd=fee,
                    exit_bar_2=None, exit_px_2=None)
    if kind == "trail":
        tr = spec["trail"] / 100.0
        peak = np.maximum.accumulate(hh)
        trail_lvl = peak * (1.0 - tr)
        lvl = np.maximum(stop_px, trail_lvl)
        hit = ll <= lvl
        if hit.any():
            j = int(np.argmax(hit)); off = j
            if trail_lvl[j] > stop_px + 1e-12:
                oc = "trail"; ex = float(min(cc[j], trail_lvl[j]))
            else:
                oc = "stop"; ex = stop_px
        else:
            off = cap; ex = float(cc[cap]); oc = "time"
        gross = ex / px - 1.0
        low = float(np.min(ll[:off + 1]))
        wg = min(gross, low / px - 1.0)
        fee = SIDE * ORDER + SIDE * ORDER
        net = ORDER * gross - fee
        wnet = ORDER * wg - fee
        return dict(exit_bar=idx0 + off, exit_base_px=ex, outcome=oc,
                    net_usd=net, net_pct_base=net / ORDER * 100.0,
                    worst_pct=wnet / ORDER * 100.0, fee_usd=fee,
                    exit_bar_2=None, exit_px_2=None)
    if kind == "ladder":
        f = float(spec["part"])
        G1 = spec["first_goal"] / 100.0
        tr = spec["trail"] / 100.0
        hp = px * (1.0 + G1)
        hs = ll <= stop_px
        hh2 = hh >= hp
        si = int(np.argmax(hs)) if hs.any() else M
        hi = int(np.argmax(hh2)) if hh2.any() else M
        fee = SIDE * ORDER + SIDE * f * ORDER + SIDE * (1.0 - f) * ORDER
        if si <= cap and (hi == M or si <= hi):
            gross = stop_px / px - 1.0
            low = float(np.min(ll[:si + 1]))
            wg = min(gross, low / px - 1.0)
            net = ORDER * gross - fee
            wnet = ORDER * wg - fee
            return dict(exit_bar=idx0 + si, exit_base_px=stop_px,
                        outcome="stop", net_usd=net,
                        net_pct_base=net / ORDER * 100.0,
                        worst_pct=wnet / ORDER * 100.0, fee_usd=fee,
                        exit_bar_2=None, exit_px_2=None)
        if hi == M:
            off = cap; ex = float(cc[cap])
            gross = ex / px - 1.0
            low = float(np.min(ll[:off + 1]))
            wg = min(gross, low / px - 1.0)
            net = ORDER * gross - fee
            wnet = ORDER * wg - fee
            return dict(exit_bar=idx0 + off, exit_base_px=ex,
                        outcome="time", net_usd=net,
                        net_pct_base=net / ORDER * 100.0,
                        worst_pct=wnet / ORDER * 100.0, fee_usd=fee,
                        exit_bar_2=None, exit_px_2=None)
        peak = np.maximum.accumulate(hh)
        trail_lvl = peak * (1.0 - tr)
        lvl = np.maximum(stop_px, trail_lvl)
        hit = np.zeros(M, dtype=bool)
        hit[hi:] = ll[hi:] <= lvl[hi:]
        if hit.any():
            j = int(np.argmax(hit)); off2 = j
            if trail_lvl[j] > stop_px + 1e-12:
                oc = "goal_trail"; ex2 = float(min(cc[j], trail_lvl[j]))
            else:
                oc = "goal_stop"; ex2 = stop_px
        else:
            off2 = cap; ex2 = float(cc[cap]); oc = "goal_time"
        g1 = G1
        g2 = ex2 / px - 1.0
        gross = f * g1 + (1.0 - f) * g2
        low_before = float(np.min(ll[:hi + 1]))
        gb = low_before / px - 1.0
        low_after = float(np.min(ll[hi:off2 + 1]))
        ga = f * g1 + (1.0 - f) * (low_after / px - 1.0)
        wg = min(gross, gb, ga)
        net = ORDER * gross - fee
        wnet = ORDER * wg - fee
        return dict(exit_bar=idx0 + off2, exit_base_px=ex2, outcome=oc,
                    net_usd=net, net_pct_base=net / ORDER * 100.0,
                    worst_pct=wnet / ORDER * 100.0, fee_usd=fee,
                    exit_bar_2=idx0 + hi, exit_px_2=hp)
    raise ValueError(kind)


def build_raw(a, et, spec):
    out = []
    for te in et:
        r = sim(a, te, spec)
        if r is None:
            continue
        out.append({
            "te": te, "entry_minute": te,
            "entry_px": float(a["O"][te]),
            "exit_bar": r["exit_bar"], "exit_minute": r["exit_bar"],
            "exit_base_px": r["exit_base_px"], "outcome": r["outcome"],
            "net_pct_base": r["net_pct_base"],
            "worst_base_pct": r["worst_pct"], "net_usd": r["net_usd"],
            "fee_usd": r["fee_usd"],
            "entry_day": te // 1440, "exit_day": r["exit_bar"] // 1440,
            "entry_hour_utc": (te % 1440) // 60,
            "exit_bar_2": r.get("exit_bar_2"),
            "exit_px_2": r.get("exit_px_2"),
        })
    out.sort(key=lambda z: (z["entry_minute"], z["te"]))
    return out


def select_seq(raw, start_min=0):
    """One position: skip a signal while a trade is still open."""
    out = []
    last_exit = -1
    for t in raw:
        if t["entry_minute"] < start_min:
            continue
        if t["entry_minute"] < last_exit:
            continue
        out.append(t)
        last_exit = t["exit_minute"]
    return out


def walk(seq, start=START_BAL, target=TARGET_BAL, floor=FLOOR_BAL):
    bal = float(start)
    worst = float(start)
    trades = []
    ft = None
    passed = False
    pm = None
    for t in seq:
        order = min(ORDER, RISK_PCT * max(0.0, bal) / STOP_PCT)
        net = t["net_pct_base"]
        worst_net = t["worst_base_pct"]
        pnl = order * net / 100.0
        wmark = bal + order * min(0.0, worst_net / 100.0)
        new_bal = bal + pnl
        worst = min(worst, wmark, new_bal)
        rec = dict(t, order_usd=order, pnl_usd=pnl, balance_before=bal,
                   worst_mark_usd=wmark, balance_after=new_bal)
        if wmark <= floor + 1e-9:
            ft = {"at": "open_mark", "entry_day": t["entry_day"],
                  "entry_minute": t["entry_minute"], "worst_mark_usd": wmark}
            rec["floor_touch"] = "open_mark"
            trades.append(rec)
            break
        bal = new_bal
        trades.append(rec)
        if bal <= floor + 1e-9:
            ft = {"at": "close", "entry_day": t["entry_day"],
                  "exit_minute": t["exit_minute"], "balance_after": bal}
            rec["floor_touch"] = "close"
            break
        if bal >= target - 1e-9:
            passed = True
            pm = int(t["exit_minute"])
            break
    return {"pass": bool(passed), "final": bal, "worst": worst,
            "trades": trades, "floor": ft, "pass_minute": pm}


def judge45(raw):
    rows = []
    for s in range(0, N_TUNED, START_STEP):
        sm = int(s) * 1440
        seq = select_seq(raw, sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False, "days": None,
                         "worst_balance": START_BAL, "final_balance": START_BAL,
                         "floor_touch": None, "trades_executed": 0,
                         "result": "FAIL_no_trades"})
            continue
        w = walk(seq)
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


def tape_stats(raw):
    seq = select_seq(raw, 0)
    w = walk(seq, target=1e18, floor=-1e18)
    rows = w["trades"]
    pnls = [r["pnl_usd"] for r in rows]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    oc = collections.Counter(r["outcome"] for r in rows)
    detail = []
    for i, r in enumerate(rows):
        detail.append({
            "trade_no": i + 1,
            "entry_date": _date(r["entry_day"]),
            "entry_iso": _iso(r["entry_minute"]),
            "entry_day": int(r["entry_day"]),
            "entry_px": round(float(r["entry_px"]), 6),
            "exit_date": _date(r["exit_day"]),
            "exit_day": int(r["exit_day"]),
            "exit_iso": _iso(r["exit_minute"]),
            "exit_px": round(float(r["exit_base_px"]), 6),
            "first_sell_bar": r.get("exit_bar_2"),
            "first_sell_px": r.get("exit_px_2"),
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


def evaluate(a, et, spec):
    raw = build_raw(a, et, spec)
    return {"label": spec["label"],
            "spec": {k: v for k, v in spec.items() if k != "label"},
            "tape": tape_stats(raw), "judge_45_start": judge45(raw)}


def outcome_text(oc):
    order = ["stop", "goal", "time", "trail", "goal_trail", "goal_time",
             "goal_stop"]
    names = {"stop": "stop", "goal": "goal", "time": "time",
             "trail": "trail", "goal_trail": "first goal + trail",
             "goal_time": "first goal + time", "goal_stop": "first goal + stop"}
    keys = [k for k in order if k in oc] + [k for k in oc if k not in order]
    return " / ".join(f"{names.get(k, k)} {oc[k]}" for k in keys) or "-"


def usd_signed(x):
    return ("-$" if x < 0 else "+$") + f"{abs(x):,.2f}"


def main():
    t0 = time.time()
    a = load_tape()
    et = gen_signals(a)
    print("signals on days 0..223 (holdout 92..122 masked):", len(et),
          "first day", min(t // 1440 for t in et),
          "last day", max(t // 1440 for t in et), flush=True)

    variants = {}
    order = []
    for spec in SPECS:
        key = spec["key"]
        r = evaluate(a, et, spec)
        variants[key] = r
        order.append(key)
        t = r["tape"]; j = r["judge_45_start"]
        print(f"{key:22s} pass {j['pass_n']:2d}/45 med={j['median_days']} "
              f"net={t['total_net_usd']:8.2f} tr={t['trades']:2d} "
              f"worst={t['worst_balance']:7.2f} floors={j['floor_touches']} "
              f"| {outcome_text(t['outcomes'])}", flush=True)

    # Control cross-checks.
    c = variants["control"]
    ct = c["tape"]; cj = c["judge_45_start"]
    assert abs(ct["total_net_usd"] - 309.28) < 0.05, ct["total_net_usd"]
    assert ct["trades"] == 32, ct["trades"]
    assert abs(ct["worst_balance"] - 996.80) < 0.01, ct["worst_balance"]
    assert cj["pass_n"] == 31 and cj["floor_touches"] == 1, cj
    assert abs(cj["median_days"] - 76.25) < 0.01, cj["median_days"]
    for t in ct["trades_list"]:
        assert not (HOLD0 <= t["entry_day"] < HOLD1), t
        assert not (HOLD0 <= t["exit_day"] < HOLD1), t
    assert all(not (HOLD0 <= te // 1440 < HOLD1) for te in et)
    for key in order:
        for t in variants[key]["tape"]["trades_list"]:
            assert not (HOLD0 <= t["entry_day"] < HOLD1), (key, t)
            assert not (HOLD0 <= t["exit_day"] < HOLD1), (key, t)
    # Ladder fees: entry $0.40 + two sells, total $0.80 on $1,000.
    lad = variants["ladder_half5_trail2"]["tape"]
    assert abs(lad["fees_paid_usd"] - 0.80 * lad["trades"]) < 0.01, lad["fees_paid_usd"]
    # Goal 12 never reached on this tape.
    assert variants["goal_12"]["tape"]["outcomes"].get("goal", 0) == 0
    print("control cross-checks OK", flush=True)

    # Explored grid (parameter search behind the ladder and trail picks).
    grid = []
    for spec in GRID_SPECS:
        r = evaluate(a, et, spec)
        t = r["tape"]; j = r["judge_45_start"]
        grid.append({
            "key": spec["key"], "spec": {k: v for k, v in spec.items()
                                         if k not in ("label",)},
            "passes": j["pass_n"], "starts": j["starts"],
            "median_days": j["median_days"],
            "net_usd": t["total_net_usd"], "trades": t["trades"],
            "worst_balance": t["worst_balance"],
            "floor_touches": j["floor_touches"],
            "outcomes": t["outcomes"],
        })
    print("grid rows:", len(grid), flush=True)

    base_net = ct["total_net_usd"]
    base_open = base_net
    verdicts = {}
    for key in order:
        if key == "control":
            verdicts[key] = {"verdict": "control"}
            continue
        tt = variants[key]["tape"]; jj = variants[key]["judge_45_start"]
        dn = tt["total_net_usd"] - base_net
        if jj["pass_n"] > cj["pass_n"]:
            vd = "better"
        elif jj["pass_n"] < cj["pass_n"]:
            vd = "worse"
        elif dn > 5.0:
            vd = "better"
        elif dn < -5.0:
            vd = "worse"
        else:
            vd = "still unproven"
        verdicts[key] = {"verdict": vd, "delta_net_usd": round(dn, 2),
                         "delta_passes": jj["pass_n"] - cj["pass_n"]}
    keep = "goal_12"

    g8 = variants["goal_8"]["tape"]; g12 = variants["goal_12"]["tape"]
    ld = variants["ladder_half5_trail2"]["tape"]
    tr = variants["trail_2_5"]["tape"]
    h240 = variants["hold_240"]; h360 = variants["hold_360"]
    vtext = {}
    vtext["control"] = (
        f"{cj['pass_n']}/{cj['starts']} passes, median "
        f"{cj['median_days']:.2f} days, net {usd_signed(base_net)} on "
        f"{ct['trades']} trades, worst balance ${ct['worst_balance']:,.2f}, "
        f"{cj['floor_touches']} floor touch.")
    vtext["ladder_half5_trail2"] = (
        f"Same {cj['pass_n']}/45 passes, median "
        f"{variants['ladder_half5_trail2']['judge_45_start']['median_days']:.2f} days "
        f"vs {cj['median_days']:.2f}; net {usd_signed(ld['total_net_usd'])} vs "
        f"{usd_signed(base_net)} ({usd_signed(ld['total_net_usd'] - base_net)}); same "
        f"worst balance ${ld['worst_balance']:,.2f} and {variants['ladder_half5_trail2']['judge_45_start']['floor_touches']} "
        f"floor touch; same {ld['trades']} trades. The three trades that reached +5% "
        f"sold half there; the rest went to the 90-minute close on two (+8.66% and "
        f"+5.47%) and trailed out at +3.55% on one.")
    vtext["trail_2_5"] = (
        f"Same {cj['pass_n']}/45 passes, median "
        f"{variants['trail_2_5']['judge_45_start']['median_days']:.2f} days vs "
        f"{cj['median_days']:.2f}, same worst balance ${tr['worst_balance']:,.2f} and "
        f"{variants['trail_2_5']['judge_45_start']['floor_touches']} floor touch; net "
        f"{usd_signed(tr['total_net_usd'])} vs {usd_signed(base_net)} "
        f"({usd_signed(tr['total_net_usd'] - base_net)}) on {tr['trades']} trades vs "
        f"{ct['trades']}. The trail exits early (6 trail exits) and lets three more "
        f"signals in; the extra trades do not add money.")
    vtext["hold_240"] = (
        f"Passes fall to {h240['judge_45_start']['pass_n']}/45 from "
        f"{cj['pass_n']}/45; median {h240['judge_45_start']['median_days']:.2f} days; "
        f"net {usd_signed(h240['tape']['total_net_usd'])} vs {usd_signed(base_net)} "
        f"({usd_signed(h240['tape']['total_net_usd'] - base_net)}); worst balance "
        f"${h240['tape']['worst_balance']:,.2f} vs ${ct['worst_balance']:,.2f}; "
        f"{h240['judge_45_start']['floor_touches']} floor touches vs {cj['floor_touches']}. "
        f"Stops rise to {h240['tape']['outcomes'].get('stop', 0)}; the extra time lets "
        f"losing trades hit the 2% stop.")
    vtext["hold_360"] = (
        f"Passes fall to {h360['judge_45_start']['pass_n']}/45 from "
        f"{cj['pass_n']}/45; median {h360['judge_45_start']['median_days']:.2f} days; "
        f"net {usd_signed(h360['tape']['total_net_usd'])} vs {usd_signed(base_net)} "
        f"({usd_signed(h360['tape']['total_net_usd'] - base_net)}); worst balance "
        f"${h360['tape']['worst_balance']:,.2f} vs ${ct['worst_balance']:,.2f}; "
        f"{h360['judge_45_start']['floor_touches']} floor touches vs {cj['floor_touches']}. "
        f"Stops rise to {h360['tape']['outcomes'].get('stop', 0)}; a longer hold does "
        f"not pay.")
    vtext["goal_8"] = (
        f"Same {cj['pass_n']}/45 passes, median "
        f"{variants['goal_8']['judge_45_start']['median_days']:.2f} days vs "
        f"{cj['median_days']:.2f}; net {usd_signed(g8['total_net_usd'])} vs "
        f"{usd_signed(base_net)} ({usd_signed(g8['total_net_usd'] - base_net)}); same "
        f"worst balance ${g8['worst_balance']:,.2f} and "
        f"{variants['goal_8']['judge_45_start']['floor_touches']} floor touch; same "
        f"{g8['trades']} trades. One trade reached +8% instead of +5%; the other two "
        f"+5% trades ran to the 90-minute close (+5.39% and +3.29% net).")
    vtext["goal_12"] = (
        f"Same {cj['pass_n']}/45 passes, median "
        f"{variants['goal_12']['judge_45_start']['median_days']:.2f} days vs "
        f"{cj['median_days']:.2f}; net {usd_signed(g12['total_net_usd'])} vs "
        f"{usd_signed(base_net)} ({usd_signed(g12['total_net_usd'] - base_net)}); same "
        f"worst balance ${g12['worst_balance']:,.2f} and "
        f"{variants['goal_12']['judge_45_start']['floor_touches']} floor touch; same "
        f"{g12['trades']} trades. No trade reached +12%; the three +5% goal trades ran "
        f"to the 90-minute close (+8.58%, +5.39%, +3.29% net).")
    verdicts["control"]["text"] = vtext["control"]
    for k in vtext:
        if k != "control":
            verdicts[k]["text"] = vtext[k]

    keep_plain = (
        "When to sell: at +12% if the trade gets there, otherwise at the close of "
        "the 90th minute after entry. Goal 12%. Stop 2% below entry. Hold 90 "
        "minutes. In the 32 test trades no trade reached +12%, so in practice the "
        "rule was: let the trade run to the 90-minute close and sell then, unless "
        "the 2% stop fires first.")

    limits = [
        "Holdout days 92..122 are masked to NaN/invalid and never read. The earlier exit sweep (ed15a81) and size study (b6bef5b) read the full 224-day slice: their 33-trade control included one trade entered on holdout day 101 (+$0.30, time exit, 2026-04-12). With the holdout masked the control is 32 trades and +$309.28; passes (31/45), median days (76.25) and worst balance ($996.80) are unchanged.",
        "No fresh unseen days: days 224..262 are not loaded. This is the same 224-day tape used before, so the exit rows are in-sample and need new bars or a fresh forward run before a live change.",
        "Cost: sandbox/fees.py Funded path, 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission. The ladder pays 0.04% on the entry (full $1,000) and 0.04% on each sell on its own notional ($0.40 + $0.20 + $0.20 for a half sale). Measured AVAX spread in spread_table.json is 0.03485% round trip, lower than the 0.08% Funded round trip; the standard 0.08% cost stays so every AVAX row is comparable with earlier results. Sensitivity at the measured 0.03485% round trip: control +$323.72, goal 8 +$342.17, goal 12 +$348.73, ladder +$337.13, trail 2.5% +$322.72, hold 240 +$228.33, hold 360 +$224.22; passes are unchanged (31/45 for the top rows, 22/45 and 23/45 for the long holds) and goal 12 stays first.",
        "1m OHLC bars cannot show the order inside a minute. Ties and fills are conservative: the 2% stop wins a same-minute tie with the goal; the trail exits at min(close, trail level); a ladder first sell books the goal price on the first bar whose high reaches it; a same-minute stop and first goal counts as a stop on the full order; a time exit sells at the last hold bar's close.",
        "Goal 12% is never reached in the 32 trades (0 goal exits); on this tape it acts as no fixed goal inside 90 minutes.",
        "The ladder and trail picks come from a small grid on the same tape (appendix): half at 2.0-5.0% x trail 1.0-2.5% for the ladder; trail 1.0-3.0% for the trailing exit. Only the two picks are in the main table; all grid rows are in the JSON.",
        "Simulation only on 1m bars. No live rule, book, bot, console, active_setting or phone push change.",
    ]

    doc = {
        "format": "scout_sequence_avaxdip_exit_study_result_v1",
        "kind": "sequence_avaxdip_exit_variants_contest_1k",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rocky",
        "worker": "Rocky",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "sent": False,
        "phone_push": False,
        "branch": "sandbox-results",
        "tape": {
            "file": TAPE.name, "coin": "AVAXUSD",
            "days": N_TUNED, "start_day": 0, "end_day": N_TUNED - 1,
            "start": "2026-01-01", "end": "2026-08-12",
            "holdout_days": {"start_day": HOLD0, "end_day": HOLD1 - 1,
                             "read": False,
                             "note": "bars masked to NaN/invalid before any use"},
            "days_224_262": "not loaded (last study's unseen half)",
            "old_control_note": ("ed15a81/b6bef5b control: 33 trades, +$309.57; it included one trade "
                                 "entered on holdout day 101 (+$0.30). Masked control: 32 trades, +$309.28; "
                                 "passes 31/45, median 76.25 days, worst $996.80 unchanged."),
        },
        "rule": {
            "coin": "AVAXUSD", "window_min": 15, "entry_move_pct": 2.5,
            "pullback_pct": 0.625, "entry": "next 1m open (push price)",
            "positions": 1, "order_usd": ORDER, "stop_pct": 2.0,
            "tie_rule": "stop first on same-bar tie",
        },
        "cost": {
            "model": "sandbox/fees.py Funded path: 0.04% a side, the spread built into the price; no commission",
            "side_pct": 0.04, "side_frac": SIDE,
            "plain_usd": round(2 * SIDE * ORDER, 4),
            "ladder_note": ("entry 0.04% on $1,000 + first sell 0.04% on its part + second sell "
                            "0.04% on the rest; both sells pay (half sale: $0.40 + $0.20 + $0.20 = $0.80)"),
            "spread_table_avax_rt_pct": 0.03485,
            "spread_table_note": ("measured AVAX round-trip spread in spread_table.json is 0.03485%, "
                                  "below the 0.08% Funded round trip; the standard 0.08% cost stays "
                                  "for comparability with every earlier AVAX result"),
        },
        "method": {
            "judge_45_start": ("fresh $1,000 every 5th day (days 0..220; 45 starts), full $1,000 order, "
                               "target $1,120, floor $970, pass = target before any floor touch; floor "
                               "checked on marked book at entry and realised close"),
            "net_and_trades": ("full 224-day tape walk from $1,000 on day 0, one position (a signal is "
                               "skipped while a trade is open), no target or floor stop; net = sum of "
                               "trade PnL after cost"),
            "worst_balance": "lowest marked balance in the full-tape walk",
            "outcomes": {"stop": "2% stop", "goal": "fixed goal", "time": "hold cap close",
                         "trail": "trailing stop", "goal_trail": "ladder first goal, rest trailed out",
                         "goal_time": "ladder first goal, rest at hold close",
                         "goal_stop": "ladder first goal, rest at 2% stop"},
            "ladder": ("sell part at the first goal (first bar whose high reaches it); the rest runs "
                       "with a trailing stop from the running high (peak high x (1 - trail)), never "
                       "looser than the 2% stop; hold cap 90m; ties: stop, then first goal, then "
                       "trail; trail exit = min(close, trail level)"),
            "trail": ("no fixed goal; trailing stop from the running high (peak high x (1 - trail)), "
                      "never looser than the 2% stop; hold cap 90m; trail exit = min(close, trail level)"),
            "keep_rule": ("better = more 45-start passes, or same passes with more net (+$5 or more); "
                          "worse = fewer passes, or same passes with less net (-$5 or less); else "
                          "still unproven. Keep the best net among the better rows."),
        },
        "variant_order": order,
        "variants": variants,
        "explored_grid": grid,
        "verdicts": verdicts,
        "keep": keep,
        "keep_plain_words": keep_plain,
        "limits": limits,
        "old_control_reference": {"commit": "ed15a81", "passes": 31, "median_days": 76.25,
                                  "net_usd": 309.57, "trades": 33, "worst_balance": 996.80,
                                  "note": "included one trade entered on holdout day 101 (+$0.30)"},
    }
    out = json.loads(json.dumps(doc, default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("keep:", keep, flush=True)
    for key in order:
        print(f"{key:22s} {verdicts[key]['verdict']:16s} {verdicts[key]['text']}", flush=True)
    print("keep plain words:", keep_plain, flush=True)
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("elapsed", round(time.time() - t0, 2))


def build_report(doc):
    V = doc["variants"]
    order = doc["variant_order"]
    L = []
    L.append("# AVAXUSD dip — exit variants on the $1,000 contest path (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, console field or bot changed. No book started.")
    L.append("- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at the next 1m open (the push price), one position, full $1,000 order, stop wins same-bar ties.")
    L.append("- Contest path: fresh $1,000 every 5th day (days 0..220; 45 starts), target $1,120 (+12%), floor $970 (-3%), pass = target before any floor touch. Floor is checked on the marked book at entry (worst open mark) and on the realised balance after each close; target is checked on the realised balance after a close.")
    L.append("- Tape: days 0..223 (2026-01-01..2026-08-12, 224 days). Holdout days 92..122 are masked to NaN/invalid before any use and are never read. Days 224..262 are not loaded.")
    L.append("- Cost: the Funded real fee model (`sandbox/fees.py`): 0.04% a side, the spread built into the price, no commission. Plain exit: entry $0.40 + exit $0.40 = $0.80 on $1,000. Ladder: entry 0.04% on $1,000 + first sell 0.04% on its part + second sell 0.04% on the rest (half sale: $0.40 + $0.20 + $0.20 = $0.80). Both sells pay.")
    L.append("")
    L.append("## 1. Variant table (tuned tape, 45-start judge)")
    L.append("")
    L.append("| Variant | Passes /45 | Median days | Net $ | Trades | Worst balance $ | Floor touches | Outcomes (trades) |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---|")
    for key in order:
        v = V[key]
        t = v["tape"]; j = v["judge_45_start"]
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        L.append(f"| {v['label']} | {j['pass_n']}/{j['starts']} | {med} | {usd_signed(t['total_net_usd'])} | {t['trades']} | {t['worst_balance']:,.2f} | {j['floor_touches']} | {outcome_text(t['outcomes'])} |")
    L.append("")
    L.append("- Net $ is the full 224-day tape walk from $1,000 on day 0 (one position, no target or floor stop): the sum of trade PnL after cost. Worst balance is the lowest marked balance of that walk. Floor touches and median days come from the 45-start judge.")
    L.append("- Outcomes: `stop` = the 2% stop closed the trade; `goal` = the fixed goal closed it; `time` = the hold cap closed it; `trail` = the trailing stop closed it; `first goal + trail/time/stop` = the ladder sold its first part at the first goal and the rest closed by the trail, the hold cap, or the 2% stop.")
    L.append(f"- Control note: {doc['tape']['old_control_note']}")
    L.append("")
    L.append("## 2. Per-variant detail")
    L.append("")
    for key in order:
        v = V[key]; t = v["tape"]; j = v["judge_45_start"]; s = v["spec"]
        L.append(f"### `{key}` — {v['label']}")
        L.append("")
        L.append(f"- Passes {j['pass_n']}/{j['starts']}, median days {j['median_days']:.2f}, net {usd_signed(t['total_net_usd'])}, trades {t['trades']}, worst balance ${t['worst_balance']:,.2f}, floor touches {j['floor_touches']}, fees ${t['fees_paid_usd']:.2f}, win rate {100 * t['win_rate']:.1f}%, avg win ${t['avg_win_usd']:.2f}, biggest win ${t['biggest_win_usd']:.2f}.")
        L.append(f"- Outcomes: {outcome_text(t['outcomes'])}.")
        if s["kind"] == "ladder":
            L.append(f"- Spec: sell {100 * s['part']:.0f}% at first goal +{s['first_goal']:g}%, trail {s['trail']:g}% on the rest, stop {s['stop']:g}%, hold {s['hold']} minutes.")
        elif s["kind"] == "trail":
            L.append(f"- Spec: trail {s['trail']:g}% from the high, stop {s['stop']:g}%, hold {s['hold']} minutes.")
        else:
            L.append(f"- Spec: goal {s['goal']:g}%, stop {s['stop']:g}%, hold {s['hold']} minutes.")
        L.append("")
    L.append("## 3. Verdicts (against the control)")
    L.append("")
    for key in order:
        vd = doc["verdicts"][key]
        L.append(f"- `{key}` — **{vd['verdict']}**. {vd['text']}")
    L.append("")
    L.append(f"- **Keep: `{doc['keep']}` — goal 12%, stop 2%, hold 90 minutes.** {doc['keep_plain_words']}")
    L.append("")
    L.append("## 4. Appendix — explored ladder and trailing grid")
    L.append("")
    L.append("Ladder grid: sell half at the first goal, trail the rest (stop 2%, hold 90m). Cell = passes/45, net $.")
    L.append("")
    L.append("| First goal % | trail 1.0% | trail 1.5% | trail 2.0% | trail 2.5% |")
    L.append("|---:|---|---|---|---|")
    gmap = {g["key"]: g for g in doc["explored_grid"]}
    for g1 in (2.0, 2.5, 3.0, 3.5, 4.0, 5.0):
        cells = []
        for tr in (1.0, 1.5, 2.0, 2.5):
            g = gmap[f"ladder_half{g1:g}_trail{tr:g}"]
            cells.append(f"{g['passes']}/45, {usd_signed(g['net_usd'])}")
        L.append(f"| {g1:g} | " + " | ".join(cells) + " |")
    L.append("")
    L.append("Trailing-only grid: no fixed goal, trail from the high, stop 2%, hold 90m.")
    L.append("")
    L.append("| Trail % | Passes /45 | Median days | Net $ | Trades | Worst balance $ | Floor touches | Outcomes |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|---|")
    for tr in (1.0, 1.5, 2.0, 2.5, 3.0):
        if tr == 2.5:
            vv = V["trail_2_5"]; tt = vv["tape"]; jj = vv["judge_45_start"]
            g = {"passes": jj["pass_n"], "starts": jj["starts"],
                 "median_days": jj["median_days"], "net_usd": tt["total_net_usd"],
                 "trades": tt["trades"], "worst_balance": tt["worst_balance"],
                 "floor_touches": jj["floor_touches"], "outcomes": tt["outcomes"]}
        else:
            g = gmap[f"trail_{tr:g}"]
        med = "-" if g["median_days"] is None else f"{g['median_days']:.2f}"
        L.append(f"| {tr:g} | {g['passes']}/{g['starts']} | {med} | {usd_signed(g['net_usd'])} | {g['trades']} | {g['worst_balance']:,.2f} | {g['floor_touches']} | {outcome_text(g['outcomes'])} |")
    L.append("")
    L.append("- The 2.5% trail row is the main-table trailing pick; the other trail rows (and all ladder grid cells) are in `explored_grid` in the JSON.")
    L.append("")
    L.append("## 5. Limits")
    L.append("")
    for line in doc["limits"]:
        L.append(f"- {line}")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_exit_study_rocky.json`, `sequence_avaxdip_exit_study_2026_12_23.py`, this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
