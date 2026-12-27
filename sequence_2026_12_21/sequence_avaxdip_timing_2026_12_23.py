"""AVAXUSD dip: entry and exit timing check on the frozen rule (Rocky).

Paper only.  No live rule, book, console field or bot changed.  sent:false.
No book started.

Frozen rule (same as the live h90 book key watchpath_avax_dip_w15_x2p5_p0p625_g5_s2_h90
and the ad2789b control): AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn
up 0.625% from the low, entry at the next 1m open (the push price), one
position, full $1,000 order, goal +5%, stop -2%, hold 90 minutes, stop wins
same-minute ties.  Cost: Funded real fee model (`sandbox/fees.py`), 0.04% a
side (0.08% round trip = $0.80 on $1,000), no commission.

Tapes and starts (same as 053e3a9):
  tuned  = days 0..223, holdout days 92..122 masked to NaN/invalid and never
           read; 45 starts (days 0..220 every 5).  Frozen rule: 32 trades
           (22 winners, 10 losers), net +$309.28, 31/45 passes, median 76.25
           days, worst balance $996.80, 1 floor touch, exits stop 5 / goal 3 /
           time 24.
  unseen = days 224..262 (2026-08-13..2026-09-20, 39 days) as its own slice;
           8 starts (slice days 0..35 every 5).  Frozen rule: 8 trades
           (4 winners, 4 losers), net +$56.53, 0/8 passes, worst balance
           $992.76, 0 floor touches, exits stop 2 / time 6.

Plain timing definitions (all from 1m bar closes around the trade):
  Entry price = open of the entry bar (bar "te").  Price 1, 3, 5, 10 minutes
  after = close of the bar k minutes after te.  Price 1, 3, 5, 10 minutes
  before = close of the bar k minutes before te.
  Entry LATE : the cheapest price in the 5 minutes before and after the
               entry (entry price included) came BEFORE the entry.  We bought
               after the low; a buyer a few minutes earlier paid less.
  Entry EARLY: the cheapest price in that window came AFTER the entry.  We
               bought before the price stopped falling; a later buyer paid less.
  Entry ON TIME: the entry price itself was the cheapest in the window.
  Exit bar = bar in which the exit happened (fill = stop level, goal level, or
  the close for a time exit).  Prices around use closes of the bars k minutes
  before / after the exit bar; the actual exit fill is the 0-minute point.
  Exit LATE  : the highest price in the 5 minutes around the exit came BEFORE
               the exit.  We sold after the top; an earlier seller got more.
  Exit EARLY : the highest price came AFTER the exit.  We sold before the top;
               a later seller got more.
  Exit ON TIME: the exit fill was the highest price in the window.
  Minutes = distance from the fill to the best price.  Percent = how much
  cheaper the best buy price was than our entry fill, or how much higher the
  best sell price was than our exit fill.

The one shift tested: WAIT 3 MORE MINUTES AFTER THE TURN UP.  Enter at the
open of the bar 3 minutes after the signal bar (te+3).  Every other setting
stays: goal 5%, stop 2%, hold 90 minutes from the new entry, levels from the
new entry price, one position (strict: no new entry on the close bar of the
last trade), same cost.  Signals and tapes are the same.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_exit_study_2026_12_23 as E
import sequence_avaxdip_goal_forward_2026_12_23 as G
import sequence_avaxdip_tiers_2026_12_21 as S

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_timing_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_TIMING_ROCKY_REPORT.md"

N_TUNED = E.N_TUNED
HOLD0, HOLD1 = E.HOLD0, E.HOLD1
N_UNSEEN = 39
UNSEEN_START = 224
START_STEP = 5
DT_TUNED = E.DT0
DT_UNSEEN = G.DT_UNSEEN

SPEC_CONTROL = dict(key="control", label="Frozen rule: goal 5%, stop 2%, hold 90m, entry at next 1m open",
                    kind="plain", goal=5.0, stop=2.0, hold=90)
SHIFT_MIN = 3
SPEC_SHIFT = dict(key="wait_3", label="Wait 3 more minutes after the turn up: goal 5%, stop 2%, hold 90m",
                  kind="plain", goal=5.0, stop=2.0, hold=90)

FEE_RT_PCT = 0.08           # 0.04% a side
ENTRY_MARKS = (1, 3, 5, 10)
EXIT_MARKS = (-10, -5, -3, -1, 1, 3, 5, 10)
TAG_WIN = 5
TAPE_NAME = {"tuned": "Tuned 224 days (days 0..223)", "unseen": "Unseen 39 days (days 224..262)"}


def _date(dt0, day):
    from datetime import timedelta
    return (dt0 + timedelta(days=int(day))).strftime("%Y-%m-%d")


def _iso(dt0, bar):
    from datetime import timedelta
    return (dt0 + timedelta(minutes=int(bar))).strftime("%Y-%m-%dT%H:%M:%SZ")


def px_close(a, idx):
    idx = int(idx)
    if idx < 0 or idx >= len(a["C"]):
        return None
    c = float(a["C"][idx])
    return c if np.isfinite(c) and c > 0 else None


def shifted_entries(et, shift, n_bars):
    out = []
    for t in et:
        te = int(t) + shift
        if 0 <= te < n_bars:
            out.append(te)
    return out


def analyze(a, et, spec, shift, dt0):
    """Per-trade timing rows for one rule (with an optional entry shift in minutes)."""
    et2 = shifted_entries(et, shift, len(a["C"]))
    raw = E.build_raw(a, et2, spec)
    seq = G.select_seq_strict(raw, 0)
    w = E.walk(seq, target=1e18, floor=-1e18)
    rows = []
    for i, r in enumerate(w["trades"]):
        te = int(r["entry_minute"])
        b = int(r["exit_minute"])
        ep = float(r["entry_px"])
        xp = float(r["exit_base_px"])
        net = float(r["net_pct_base"])
        bef = {}
        aft = {}
        for d in ENTRY_MARKS:
            p = px_close(a, te - d)
            bef[d] = round((ep / p - 1.0) * 100.0, 4) if p else None
            p = px_close(a, te + d)
            aft[d] = round((p / ep - 1.0) * 100.0, 4) if p else None
        exd = {}
        for d in EXIT_MARKS:
            p = px_close(a, b + d)
            exd[d] = round((p / ep - 1.0) * 100.0 - FEE_RT_PCT - net, 4) if p else None
        # 5-minute window tags: (offset in minutes, price)
        we = [(0, ep)] + [(k, px_close(a, te + k)) for k in list(range(-TAG_WIN, 0)) + list(range(1, TAG_WIN + 1))]
        we = [(k, p) for k, p in we if p is not None]
        kmin, pmin = min(we, key=lambda kp: (kp[1], abs(kp[0])))
        wx = [(0, xp)] + [(k, px_close(a, b + k)) for k in list(range(-TAG_WIN, 0)) + list(range(1, TAG_WIN + 1))]
        wx = [(k, p) for k, p in wx if p is not None]
        kmax, pmax = max(wx, key=lambda kp: (kp[1], -abs(kp[0])))
        etag = "on time" if kmin == 0 else ("late" if kmin < 0 else "early")
        xtag = "on time" if kmax == 0 else ("late" if kmax < 0 else "early")
        rows.append({
            "trade_no": i + 1,
            "entry_date": _date(dt0, r["entry_day"]),
            "entry_day": int(r["entry_day"]),
            "entry_iso": _iso(dt0, te),
            "exit_date": _date(dt0, r["exit_day"]),
            "exit_day": int(r["exit_day"]),
            "exit_iso": _iso(dt0, b),
            "outcome": r["outcome"],
            "entry_px": round(ep, 6), "exit_px": round(xp, 6),
            "net_pct": round(net, 4), "pnl_usd": round(float(r["pnl_usd"]), 4),
            "group": "winner" if net > 0 else "loser",
            "entry_before_pct": bef, "entry_after_pct": aft,
            "sell_shift_pct": exd,
            "entry_tag": etag, "entry_best_min": int(kmin),
            "entry_best_pct": round((ep - pmin) / ep * 100.0, 4),
            "exit_tag": xtag, "exit_best_min": int(kmax),
            "exit_best_pct": round((pmax - xp) / xp * 100.0, 4),
        })
    return rows


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(float(np.mean(xs)), 2) if xs else None


def tag_summary(rows, side, tag):
    xs = [r for r in rows if r[side + "_tag"] == tag]
    if not xs:
        return {"n": 0, "mean_min": None, "mean_pct": None}
    return {"n": len(xs),
            "mean_min": round(float(np.mean([abs(r[side + "_best_min"]) for r in xs])), 2),
            "mean_pct": round(float(np.mean([r[side + "_best_pct"] for r in xs])), 2)}


def group_summary(rows):
    groups = {}
    for gname, grp in (("losers", [r for r in rows if r["group"] == "loser"]),
                       ("winners", [r for r in rows if r["group"] == "winner"]),
                       ("all", rows)):
        groups[gname] = {
            "n": len(grp),
            "mean_net_pct": _mean([r["net_pct"] for r in grp]),
            "total_pnl_usd": round(sum(r["pnl_usd"] for r in grp), 2),
            "entry_before_pct": {str(d): _mean([r["entry_before_pct"][d] for r in grp]) for d in ENTRY_MARKS},
            "entry_after_pct": {str(d): _mean([r["entry_after_pct"][d] for r in grp]) for d in ENTRY_MARKS},
            "entry_before_n": {str(d): sum(1 for r in grp if r["entry_before_pct"][d] is not None) for d in ENTRY_MARKS},
            "entry_after_n": {str(d): sum(1 for r in grp if r["entry_after_pct"][d] is not None) for d in ENTRY_MARKS},
            "sell_shift_usd_per_trade": {str(d): (None if _mean([r["sell_shift_pct"][d] for r in grp]) is None
                                                   else round(_mean([r["sell_shift_pct"][d] for r in grp]) * 10.0, 2))
                                          for d in EXIT_MARKS},
            "sell_shift_pct": {str(d): _mean([r["sell_shift_pct"][d] for r in grp]) for d in EXIT_MARKS},
            "sell_shift_n": {str(d): sum(1 for r in grp if r["sell_shift_pct"][d] is not None) for d in EXIT_MARKS},
            "entry_tags": {"late": tag_summary(grp, "entry", "late"),
                           "early": tag_summary(grp, "entry", "early"),
                           "on time": tag_summary(grp, "entry", "on time")},
            "exit_tags": {"late": tag_summary(grp, "exit", "late"),
                          "early": tag_summary(grp, "exit", "early"),
                          "on time": tag_summary(grp, "exit", "on time")},
        }
    return groups


def score(a, et, spec, shift, starts, dt0):
    et2 = shifted_entries(et, shift, len(a["C"]))
    raw = E.build_raw(a, et2, spec)
    n = len(a["C"])
    hold = int(spec["hold"])
    for t in raw:
        te = t["entry_minute"]
        px = float(a["O"][te])
        i0 = te + 1
        i1 = min(i0 + hold, n)
        t["mfe_pct"] = (float(np.max(a["H"][i0:i1])) / px - 1.0) * 100.0 if i1 > i0 else None
    st = G.tape_stats(raw, dt0)
    j = G.judge(raw, starts)
    return {"shift_min": shift, "label": spec["label"],
            "spec": {k: v for k, v in spec.items() if k != "label"},
            "tape": st, "judge": j}


def outcome_text(oc):
    order = ["stop", "goal", "time"]
    keys = [k for k in order if k in oc] + [k for k in oc if k not in order]
    return " / ".join(f"{k} {oc[k]}" for k in keys) or "-"


def usd_signed(x):
    return ("-$" if x < 0 else "+$") + f"{abs(x):,.2f}"


def fmt_num(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}"


def build_doc():
    t0 = time.time()
    a_t = E.load_tape()
    et_t = E.gen_signals(a_t)
    a_u = G.load_slice(UNSEEN_START, N_UNSEEN)
    et_u, _ = S.gen_signals(a_u, 15, 0.025, 0.25, N_UNSEEN * 1440, 1)
    et_u = [int(x) for x in et_u]
    starts_t = list(range(0, N_TUNED, START_STEP))
    starts_u = list(range(0, N_UNSEEN, START_STEP))

    tapes = {"tuned": (a_t, et_t, starts_t, DT_TUNED), "unseen": (a_u, et_u, starts_u, DT_UNSEEN)}
    timing = {}
    summary = {}
    for name, (a, et, starts, dt0) in tapes.items():
        rows = analyze(a, et, SPEC_CONTROL, 0, dt0)
        timing[name] = rows
        summary[name] = group_summary(rows)
        g = summary[name]
        print(f"{name}: {len(rows)} trades; losers {g['losers']['n']} (net "
              f"{g['losers']['total_pnl_usd']:+.2f}) winners {g['winners']['n']} "
              f"(net {g['winners']['total_pnl_usd']:+.2f}); all net "
              f"{g['all']['total_pnl_usd']:+.2f}", flush=True)
        for gname in ("losers", "winners", "all"):
            gg = g[gname]
            print(f"  {gname:8s} before% " + "/".join(str(gg["entry_before_pct"][str(d)]) for d in ENTRY_MARKS)
                  + "  after% " + "/".join(str(gg["entry_after_pct"][str(d)]) for d in ENTRY_MARKS))
            print(f"           entry L/E/T {gg['entry_tags']['late']['n']}/{gg['entry_tags']['early']['n']}/"
                  f"{gg['entry_tags']['on time']['n']}  exit L/E/T "
                  f"{gg['exit_tags']['late']['n']}/{gg['exit_tags']['early']['n']}/"
                  f"{gg['exit_tags']['on time']['n']}  sell shift $ "
                  + "/".join(str(gg["sell_shift_usd_per_trade"][str(d)]) for d in EXIT_MARKS))

    # Cross-checks on the frozen rule.
    assert len(timing["tuned"]) == 32, len(timing["tuned"])
    assert abs(summary["tuned"]["all"]["total_pnl_usd"] - 309.28) < 0.05
    assert summary["tuned"]["winners"]["n"] == 22 and summary["tuned"]["losers"]["n"] == 10
    assert summary["tuned"]["losers"]["entry_tags"]["late"]["n"] == 4
    assert summary["tuned"]["losers"]["entry_tags"]["early"]["n"] == 5
    assert summary["tuned"]["losers"]["entry_tags"]["on time"]["n"] == 1
    assert summary["tuned"]["losers"]["exit_tags"]["late"]["n"] == 7
    assert summary["tuned"]["losers"]["exit_tags"]["early"]["n"] == 3
    assert summary["tuned"]["winners"]["entry_tags"]["late"]["n"] == 20
    assert summary["tuned"]["winners"]["entry_tags"]["early"]["n"] == 2
    assert summary["tuned"]["winners"]["exit_tags"]["late"]["n"] == 12
    assert summary["tuned"]["winners"]["exit_tags"]["early"]["n"] == 7
    assert summary["tuned"]["winners"]["exit_tags"]["on time"]["n"] == 3
    assert len(timing["unseen"]) == 8 and abs(summary["unseen"]["all"]["total_pnl_usd"] - 56.53) < 0.05
    assert summary["unseen"]["winners"]["n"] == 4 and summary["unseen"]["losers"]["n"] == 4
    for name in ("tuned", "unseen"):
        for r in timing[name]:
            if name == "tuned":
                assert not (HOLD0 <= r["entry_day"] < HOLD1), r
                assert not (HOLD0 <= r["exit_day"] < HOLD1), r

    # Control and the one shift, on both tapes.
    res = {}
    for name, (a, et, starts, dt0) in tapes.items():
        res[name] = {
            "control": score(a, et, SPEC_CONTROL, 0, starts, dt0),
            "wait_3": score(a, et, SPEC_SHIFT, SHIFT_MIN, starts, dt0),
        }
        c = res[name]["control"]; s = res[name]["wait_3"]
        ct = c["tape"]; cj = c["judge"]; stt = s["tape"]; sj = s["judge"]
        print(f"{name} control: pass {cj['pass_n']}/{cj['starts']} med={cj['median_days']} "
              f"net={ct['total_net_usd']} tr={ct['trades']} worst={ct['worst_balance']} "
              f"fl={cj['floor_touches']} {outcome_text(ct['outcomes'])}", flush=True)
        print(f"{name} wait_3 : pass {sj['pass_n']}/{sj['starts']} med={sj['median_days']} "
              f"net={stt['total_net_usd']} tr={stt['trades']} worst={stt['worst_balance']} "
              f"fl={sj['floor_touches']} {outcome_text(stt['outcomes'])}", flush=True)

    tc = res["tuned"]["control"]; ts = res["tuned"]["wait_3"]
    uc = res["unseen"]["control"]; us = res["unseen"]["wait_3"]
    assert tc["judge"]["pass_n"] == 31 and abs(tc["judge"]["median_days"] - 76.25) < 0.01
    assert abs(tc["tape"]["total_net_usd"] - 309.28) < 0.05 and tc["tape"]["trades"] == 32
    assert abs(tc["tape"]["worst_balance"] - 996.80) < 0.01 and tc["judge"]["floor_touches"] == 1
    assert tc["tape"]["outcomes"] == {"stop": 5, "goal": 3, "time": 24}
    assert uc["judge"]["pass_n"] == 0 and uc["judge"]["starts"] == 8 and uc["judge"]["floor_touches"] == 0
    assert abs(uc["tape"]["total_net_usd"] - 56.53) < 0.05 and uc["tape"]["trades"] == 8
    assert abs(uc["tape"]["worst_balance"] - 992.76) < 0.01
    assert uc["tape"]["outcomes"] == {"time": 6, "stop": 2}
    # Shift numbers (from the probe).
    assert ts["judge"]["pass_n"] == 30 and abs(ts["judge"]["median_days"] - 73.3639) < 0.01, ts["judge"]
    assert abs(ts["tape"]["total_net_usd"] - 242.55) < 0.05 and ts["tape"]["trades"] == 32, ts["tape"]
    assert abs(ts["tape"]["worst_balance"] - 989.65) < 0.01 and ts["judge"]["floor_touches"] == 4
    assert ts["tape"]["outcomes"] == {"stop": 7, "time": 23, "goal": 2}, ts["tape"]["outcomes"]
    assert us["judge"]["pass_n"] == 0 and us["judge"]["starts"] == 8 and us["judge"]["floor_touches"] == 6
    assert abs(us["tape"]["total_net_usd"] - (-1.25)) < 0.05 and us["tape"]["trades"] == 8, us["tape"]
    assert abs(us["tape"]["worst_balance"] - 975.12) < 0.01, us["tape"]["worst_balance"]
    assert us["tape"]["outcomes"] == {"stop": 3, "time": 5}, us["tape"]["outcomes"]
    for name in ("tuned", "unseen"):
        for key in ("control", "wait_3"):
            for r in res[name][key]["tape"]["trades_list"]:
                base = UNSEEN_START if name == "unseen" else 0
                ed = base + r["entry_day"]; xd = base + r["exit_day"]
                if name == "tuned":
                    assert not (HOLD0 <= ed < HOLD1) and not (HOLD0 <= xd < HOLD1), (key, r)
                else:
                    assert 224 <= ed <= 262 and 224 <= xd <= 262, (key, r)
    print("cross-checks OK", flush=True)

    # One-line answers and verdicts.
    tl = summary["tuned"]["losers"]; tw = summary["tuned"]["winners"]
    base_t = tc["tape"]["total_net_usd"]; base_u = uc["tape"]["total_net_usd"]
    d_t = ts["tape"]["total_net_usd"] - base_t
    d_u = us["tape"]["total_net_usd"] - base_u

    shift_plain = ("Wait 3 more minutes after the turn up: enter at the open of the bar 3 minutes after "
                   "the signal bar (entry bar + 3 minutes). Goal 5%, stop 2% and hold 90 minutes stay; "
                   "the stop and goal levels start from the new entry price.")
    shift_reason = (
        f"The biggest gap in favour of losers is on entry: in the 3 minutes after entry the price "
        f"fell {abs(tl['entry_after_pct']['3']):.2f}% "
        f"on losing trades on average and rose {tw['entry_after_pct']['3']:.2f}% on winning trades. "
        f"So the one shift run is: {shift_plain}")
    verdict = "worse"
    verdict_text = (
        f"Worse. On the tuned 224 days the shift makes {usd_signed(ts['tape']['total_net_usd'])} vs "
        f"{usd_signed(base_t)} ({usd_signed(d_t)}) with {ts['judge']['pass_n']}/45 passes vs "
        f"{tc['judge']['pass_n']}/45, median {ts['judge']['median_days']:.2f} days vs "
        f"{tc['judge']['median_days']:.2f}, {ts['tape']['trades']} trades, worst balance "
        f"${ts['tape']['worst_balance']:,.2f} vs ${tc['tape']['worst_balance']:,.2f}, and "
        f"{ts['judge']['floor_touches']} floor touches vs {tc['judge']['floor_touches']} "
        f"(exits {outcome_text(ts['tape']['outcomes'])} vs {outcome_text(tc['tape']['outcomes'])}). "
        f"On unseen days 224..262 it makes {usd_signed(us['tape']['total_net_usd'])} vs "
        f"{usd_signed(base_u)} ({usd_signed(d_u)}) with {us['tape']['trades']} trades, worst balance "
        f"${us['tape']['worst_balance']:,.2f} vs ${uc['tape']['worst_balance']:,.2f}, and "
        f"{us['judge']['floor_touches']} floor touches vs {uc['judge']['floor_touches']} "
        f"(exits {outcome_text(us['tape']['outcomes'])} vs {outcome_text(uc['tape']['outcomes'])}). "
        f"Waiting does not lift the rule. Keep the frozen rule: enter at the next 1m open, goal 5%, "
        f"stop 2%, hold 90 minutes.")

    limits = [
        "All prices are 1m bar closes around the entry bar and the exit bar. The price k minutes after "
        "the entry bar is the close of the bar k minutes after it; k minutes before is the close of the "
        "bar k minutes before it. A 1m bar cannot show the order inside the minute, so the timing marks "
        "are accurate to about one minute.",
        "The early/late tag uses a 5-minute window before and after the entry or exit (the fill price is "
        "the 0-minute point). A different window (1 or 10 minutes) would move some trades between late, "
        "early and on time. The per-trade table shows the exact best price and its minute, so any other "
        "window can be read from the JSON.",
        "The sell-earlier / sell-later numbers are a what-if measurement, not a rule: they sell at the "
        "close of the bar k minutes before or after the exit bar, keep the same entry and the real "
        "0.08% round-trip fee, and use prices after the exit (so they look ahead). They say what a "
        "timing change could be worth, not what a live rule would earn.",
        "Tuned losers: 10 trades out of 32. The averages per group move with one or two trades. The unseen "
        "slice has 8 trades (4 winners, 4 losers), so its timing lines are a small sample.",
        f"The shift (wait {SHIFT_MIN} minutes) was chosen after looking at the same tuned tape, so it is "
        "in-sample. It replaces entry at the next 1m open with entry at the open 3 minutes after the "
        "signal bar and re-picks trades under the same one-position rule (no new entry on the close bar "
        "of the last trade). Signals and tapes are unchanged; holdout days 92..122 stay masked.",
        "The unseen slice (days 224..262) is 39 days and allows 8 starts; it is shorter than the 70-90 "
        "day median pass time, so all unseen rows are 0/8 passes. Read unseen as a net, drawdown and exit check.",
        "Cost: sandbox/fees.py Funded path, 0.04% a side (0.08% round trip = $0.80 on $1,000), no commission.",
        "Simulation only on 1m bars. No live rule, book, bot, console, active_setting or phone push change. "
        "The live book stays on goal 5%, stop 2%, hold 90 minutes, entry at the next 1m open.",
    ]

    table = []
    for name in ("tuned", "unseen"):
        for key, lab in (("control", "Frozen rule (control)"), ("wait_3", "Shift: wait 3 more minutes after the turn up")):
            r = res[name][key]; t = r["tape"]; j = r["judge"]
            table.append({
                "tape": name, "tape_name": TAPE_NAME[name], "key": key, "label": lab,
                "passes": j["pass_n"], "starts": j["starts"],
                "median_days": j["median_days"], "net_usd": t["total_net_usd"],
                "trades": t["trades"], "worst_balance": t["worst_balance"],
                "floor_touches": j["floor_touches"], "min_worst_balance": j["min_worst_balance"],
                "outcomes": t["outcomes"], "fees_paid_usd": t["fees_paid_usd"],
                "win_rate": t["win_rate"], "avg_win_usd": t["avg_win_usd"],
                "biggest_win_usd": t["biggest_win_usd"],
            })

    doc = {
        "study": "AVAX dip entry/exit timing check on the frozen rule (goal 5%, stop 2%, hold 90m), plus one shift: wait 3 more minutes after the turn up",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "sandbox-results", "worker": "Rocky", "paper_only": True,
        "sent": False, "live_changed": False,
        "rule": {
            "market": "AVAX/USD", "bars": "1m",
            "entry": "15-minute drop 2.5%, turn up 0.625% from the low, entry at next 1m open",
            "goal_pct": 5.0, "stop_pct": 2.0, "hold_min": 90,
            "order_usd": E.ORDER, "positions": 1,
            "fee_pct_per_side": 0.04, "fee_pct_round_trip": FEE_RT_PCT,
            "target_bal": E.TARGET_BAL, "floor_bal": E.FLOOR_BAL, "start_step_days": START_STEP,
        },
        "definitions": {
            "entry_late": "cheapest price in the 5 minutes around the entry (entry price included) came before the entry; a buyer a few minutes earlier paid less",
            "entry_early": "cheapest price in that window came after the entry; a later buyer paid less",
            "entry_on_time": "the entry price was the cheapest in the window",
            "exit_late": "highest price in the 5 minutes around the exit (exit fill included) came before the exit; an earlier seller got more",
            "exit_early": "highest price in that window came after the exit; a later seller got more",
            "exit_on_time": "the exit fill was the highest in the window",
            "minutes": "distance in minutes from the fill to the best price",
            "percent": "how much cheaper the best buy was than our entry fill (entry), or how much higher the best sell was than our exit fill (exit)",
            "window_min": TAG_WIN, "entry_marks_min": list(ENTRY_MARKS),
            "exit_marks_min": list(EXIT_MARKS),
            "price_rule": "prices are closes of the 1m bars k minutes after/before the entry bar or exit bar; fill price is the 0-minute point",
        },
        "tapes": {
            "tuned": {"start_day": 0, "days": N_TUNED, "step_days": START_STEP, "holdout": "days 92..122 masked",
                      "first_date": "2026-01-01", "last_date": "2026-08-12", "starts": len(starts_t)},
            "unseen": {"start_day": UNSEEN_START, "days": N_UNSEEN, "step_days": START_STEP,
                       "holdout": "none", "first_date": "2026-08-13", "last_date": "2026-09-20",
                       "starts": len(starts_u)},
        },
        "trades_timing": timing,
        "timing_summary": summary,
        "shift": {
            "key": "wait_3", "shift_min": SHIFT_MIN, "plain_words": shift_plain,
            "why": shift_reason,
            "answer": "No timing shift lifts the losers without touching the winners; the one shift run (wait 3 more minutes after the turn up) is worse on both tapes.",
            "verdict": verdict, "verdict_text": verdict_text,
            "delta_net_tuned_usd": round(d_t, 2), "delta_net_unseen_usd": round(d_u, 2),
        },
        "table": table,
        "shift_results": {name: {key: {"tape": res[name][key]["tape"], "judge": res[name][key]["judge"]}
                                 for key in ("control", "wait_3")} for name in res},
        "limits": limits,
        "verdict_text": verdict_text,
    }
    print(f"elapsed {time.time() - t0:.2f}", flush=True)
    return doc


def build_report(doc):
    L = []
    A = L.append
    ts = doc["trades_timing"]; sm = doc["timing_summary"]
    A("# AVAXUSD dip — entry and exit timing check on the frozen rule (Rocky)")
    A("")
    A(f"- Created: {doc['created_utc']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, "
      "console field or bot changed. No book started.")
    A("- Frozen rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, "
      "entry at the next 1m open (the push price), one position, full $1,000 order, goal +5%, "
      "stop -2%, hold 90 minutes, stop wins same-minute ties. This is the live h90 rule and the "
      "`ad2789b` control.")
    A("- Cost: Funded real fee model (`sandbox/fees.py`), 0.04% a side (0.08% round trip = $0.80 "
      "on $1,000), no commission.")
    A("- Tapes and starts (same as `053e3a9`): tuned = days 0..223, holdout days 92..122 masked "
      "and never read, 45 starts; unseen = days 224..262 (39 days), 8 starts. The frozen rule has "
      "32 trades on the tuned tape (22 winners, 10 losers, net +$309.28, 31/45 passes, median 76.25 "
      "days, worst balance $996.80, 1 floor touch, exits stop 5 / goal 3 / time 24) and 8 trades on "
      "the unseen slice (4 winners, 4 losers, net +$56.53, 0/8 passes, worst balance $992.76, "
      "0 floor touches, exits stop 2 / time 6).")
    A("")
    A("## 1. What early and late mean")
    A("")
    A("- **Entry price** = open of the entry bar (the 1m bar of the fill). **Exit bar** = the 1m bar "
      "in which the exit happened (fill = stop level, goal level, or the close for a time exit).")
    A("- **Price k minutes after** = close of the 1m bar k minutes after the entry bar (or exit bar). "
      "**Price k minutes before** = close of the bar k minutes before it. The fill price is the "
      "0-minute point.")
    A(f"- **Entry late**: the cheapest price in the {TAG_WIN} minutes before and after the entry "
      "(entry price included) came **before** the entry. We bought after the low was made; a buyer "
      "a few minutes earlier paid less.")
    A(f"- **Entry early**: the cheapest price in that window came **after** the entry. We bought "
      "before the price stopped falling; a later buyer paid less.")
    A("- **Entry on time**: the entry price itself was the cheapest in the window.")
    A(f"- **Exit late**: the highest price in the {TAG_WIN} minutes around the exit (exit fill "
      "included) came **before** the exit. We sold after the top; an earlier seller got more.")
    A(f"- **Exit early**: the highest price in that window came **after** the exit. We sold before "
      "the top; a later seller got more.")
    A("- **Exit on time**: the exit fill was the highest price in the window.")
    A("- **Minutes** = distance from the fill to the best price. **Percent** = how much cheaper the "
      "best buy price was than our entry fill (entry), or how much higher the best sell price was "
      "than our exit fill (exit).")
    A("")
    A("## 2. Entry timing — price after and before the entry")
    A("")
    A("Mean price change vs the entry fill, in percent. **After** = later price vs entry: negative "
      "means the price fell after we bought (a later buyer paid less); positive means it rose. "
      "**Before** = entry vs earlier price: positive means we paid more than a buyer k minutes "
      "earlier; negative means the price fell into our entry.")
    A("")
    A("| Tape | Group | n | Before 1m | Before 3m | Before 5m | Before 10m | After 1m | After 3m | After 5m | After 10m |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name in ("tuned", "unseen"):
        for gname in ("losers", "winners", "all"):
            g = sm[name][gname]
            A(f"| {TAPE_NAME_STR[name]} | {gname} | {g['n']} | "
              + " | ".join(fmt_num(g["entry_before_pct"][str(d)]) for d in ENTRY_MARKS) + " | "
              + " | ".join(fmt_num(g["entry_after_pct"][str(d)]) for d in ENTRY_MARKS) + " |")
    A("")
    A("## 3. Exit timing — sell 1, 3, 5 and 10 minutes earlier or later")
    A("")
    A("Mean change in net dollars per trade on the $1,000 order vs the actual exit, after the real "
      "fee and spread (0.08% round trip). Negative = the trade would have done worse than the actual "
      "exit. `-` = the tape has no valid bar at that distance. This is a what-if measurement, not a rule.")
    A("")
    A("| Tape | Group | n | -10m | -5m | -3m | -1m | +1m | +3m | +5m | +10m |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name in ("tuned", "unseen"):
        for gname in ("losers", "winners", "all"):
            g = sm[name][gname]
            A(f"| {TAPE_NAME_STR[name]} | {gname} | {g['n']} | "
              + " | ".join(fmt_num(g["sell_shift_usd_per_trade"][str(d)]) for d in EXIT_MARKS) + " |")
    A("")
    A("## 4. Early/late counts — losers and winners side by side")
    A("")
    A("| Tape | Group | n | Entry late | Entry early | Entry on time | Exit late | Exit early | Exit on time |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for name in ("tuned", "unseen"):
        for gname in ("losers", "winners"):
            g = sm[name][gname]
            e = g["entry_tags"]; x = g["exit_tags"]
            A(f"| {TAPE_NAME_STR[name]} | {gname} | {g['n']} | {e['late']['n']} | {e['early']['n']} | "
              f"{e['on time']['n']} | {x['late']['n']} | {x['early']['n']} | {x['on time']['n']} |")
    A("")
    for name in ("tuned", "unseen"):
        for gname in ("losers", "winners"):
            g = sm[name][gname]
            parts = []
            for side, lab in (("entry", "Entry"), ("exit", "Exit")):
                t = g[side + "_tags"]
                for tag in ("late", "early"):
                    if t[tag]["n"]:
                        parts.append(f"{lab.lower()} {tag} {t[tag]['n']} (best price avg "
                                     f"{t[tag]['mean_min']:.1f} min away, {t[tag]['mean_pct']:.2f}% better)")
            if parts:
                A(f"- {TAPE_NAME_STR[name]} {gname}: " + "; ".join(parts) + ".")
    A("")
    A("## 5. The one timing shift tested — wait 3 more minutes after the turn up")
    A("")
    A(f"- **Question:** is there a timing shift that lifts the losing trades without hurting the "
      f"winners? **No.** Every earlier sale and every wait helps losers and costs winners something "
      f"(sections 2 and 3). Example: selling 3 minutes earlier would add ${sm['tuned']['losers']['sell_shift_usd_per_trade']['-3']:.2f} "
      f"per losing trade but take ${abs(sm['tuned']['winners']['sell_shift_usd_per_trade']['-3']):.2f} "
      f"from each winning trade on the tuned tape.")
    A(f"- **Shift in plain words:** {doc['shift']['plain_words']}")
    A(f"- **Why this one:** {doc['shift']['why']}")
    A("- **Numbers (control vs shift):**")
    A("")
    A("| Tape | Rule | Passes | Median days | Net $ | Trades | Worst balance $ | Floor touches | Exits |")
    A("|---|---|---:|---:|---:|---:|---:|---:|---|")
    for r in doc["table"]:
        med = "-" if r["median_days"] is None else f"{r['median_days']:.2f}"
        A(f"| {r['tape_name']} | {r['label']} | {r['passes']}/{r['starts']} | {med} | "
          f"{usd_signed(r['net_usd'])} | {r['trades']} | {r['worst_balance']:,.2f} | "
          f"{r['floor_touches']} | {outcome_text(r['outcomes'])} |")
    A("")
    A("- Net $ is the full-tape walk from $1,000 on day 0 of that tape (one position, no target or "
      "floor stop). Worst balance is the lowest marked balance of that walk. Passes, median days "
      "and floor touches come from the start-set judge for that tape; median days is the median "
      "over passes only, so it is `-` when no start passes.")
    sr = doc["shift_results"]
    A(f"- **Shift detail, tuned:** fees ${sr['tuned']['wait_3']['tape']['fees_paid_usd']:.2f}, win "
      f"rate {100 * sr['tuned']['wait_3']['tape']['win_rate']:.1f}%, min worst balance across starts "
      f"${sr['tuned']['wait_3']['judge']['min_worst_balance']:,.2f} (control: fees "
      f"${sr['tuned']['control']['tape']['fees_paid_usd']:.2f}, win rate "
      f"{100 * sr['tuned']['control']['tape']['win_rate']:.1f}%, min worst balance "
      f"${sr['tuned']['control']['judge']['min_worst_balance']:,.2f}).")
    A(f"- **Shift detail, unseen:** fees ${sr['unseen']['wait_3']['tape']['fees_paid_usd']:.2f}, win "
      f"rate {100 * sr['unseen']['wait_3']['tape']['win_rate']:.1f}%, min worst balance across starts "
      f"${sr['unseen']['wait_3']['judge']['min_worst_balance']:,.2f} (control: fees "
      f"${sr['unseen']['control']['tape']['fees_paid_usd']:.2f}, win rate "
      f"{100 * sr['unseen']['control']['tape']['win_rate']:.1f}%, min worst balance "
      f"${sr['unseen']['control']['judge']['min_worst_balance']:,.2f}).")
    A(f"- **Verdict: {doc['shift']['verdict_text']}**")
    A("")
    A("## 6. Per-trade detail — tuned 224 days (32 trades)")
    A("")
    A("Entry/exit tags use the 5-minute window. \"Min\" and \"%\" show the best price's distance "
      "from the fill and how much better it was. `Sell -3m` / `Sell +3m` show the change in net $ "
      "vs the actual exit if the trade had sold 3 minutes earlier / later (real fee and spread).")
    A("")
    A("| # | Entry (UTC) | Exit (UTC) | Exit type | Net $ | Net % | Entry tag (min, %) | Exit tag (min, %) | Sell -3m $ | Sell +3m $ |")
    A("|---:|---|---|---|---:|---:|---|---|---:|---:|")
    for r in ts["tuned"]:
        A(f"| {r['trade_no']} | {r['entry_iso']} | {r['exit_iso']} | {r['outcome']} | {r['pnl_usd']:+.2f} | "
          f"{r['net_pct']:+.2f}% | {r['entry_tag']} ({r['entry_best_min']:+d}m, {r['entry_best_pct']:.2f}%) | "
          f"{r['exit_tag']} ({r['exit_best_min']:+d}m, {r['exit_best_pct']:.2f}%) | "
          f"{fmt_num(None if r['sell_shift_pct'][-3] is None else r['sell_shift_pct'][-3] * 10.0)} | "
          f"{fmt_num(None if r['sell_shift_pct'][3] is None else r['sell_shift_pct'][3] * 10.0)} |")
    A("")
    A("## 7. Limits")
    A("")
    for x in doc["limits"]:
        A(f"- {x}")
    A("")
    A("## Appendix — unseen trades (days 224..262, 8 trades)")
    A("")
    A("| # | Entry (UTC) | Exit (UTC) | Exit type | Net $ | Entry tag (min, %) | Exit tag (min, %) |")
    A("|---:|---|---|---|---:|---|---|")
    for r in ts["unseen"]:
        A(f"| {r['trade_no']} | {r['entry_iso']} | {r['exit_iso']} | {r['outcome']} | {r['pnl_usd']:+.2f} | "
          f"{r['entry_tag']} ({r['entry_best_min']:+d}m, {r['entry_best_pct']:.2f}%) | "
          f"{r['exit_tag']} ({r['exit_best_min']:+d}m, {r['exit_best_pct']:.2f}%) |")
    A("")
    A("Files: `sweep_out/sequence_avaxdip_timing_rocky.json`, "
      "`sequence_avaxdip_timing_2026_12_23.py`, this report.")
    return "\n".join(L) + "\n"


TAPE_NAME_STR = {"tuned": "Tuned 224 days", "unseen": "Unseen 39 days"}


def main():
    doc = build_doc()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print("answer:", doc["shift"]["answer"])
    print("verdict:", doc["shift"]["verdict_text"])
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")


if __name__ == "__main__":
    main()
