"""AVAXUSD dip: maker orders at the push price on the 90-minute rule (Rocky).

Paper only.  No live file, config or book changed.

Rule under test (from the exit sweep): AVAX/USD, 1m bars, 15-minute drop
of 2.5%, turn up 0.625% from the low, market entry at the next 1m open,
goal +5%, stop -2%, hold 90 minutes, one position, stop wins same-bar
ties, $1,000 order.

Tapes:
  Tuned : days 0..223  (2026-01-01..2026-08-12, 224 days).
  Unseen: days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00
          UTC, 39 days), loaded as its own slice.  Holdout days 92-122 are
          never read.

Entries:
  market            : buy at the open of the bar after the trigger close
                      (baseline, taker entry).
  limit_push_<N>m   : resting buy limit at the push price = the trigger
                      close (the turn-up bar close), placed when that bar
                      closes and live for the next N 1m bars (N = 1, 2, 5,
                      10).  Fill if a bar low trades at or below the push
                      price.  Fill price = push price (conservative: if a
                      bar opens below the push, the fill is still booked at
                      the push price, not at the better open).  Exits scan
                      from the bar after the fill bar.  No fill in N bars =
                      miss; the signal is skipped.  A new signal cancels an
                      older unfilled order.  A signal while a filled trade
                      is open is skipped.

Exits:
  market_exit      : goal +5%, stop -2%, 90-minute time exit, all at market.
  limit_goal_exit  : goal +5% as a resting sell limit (maker when it fills);
                     stop -2% and the 90-minute time exit stay at market.

Fees, two separate pictures (never mixed):
  fee     : maker 0.40% a side (0.0040), taker 0.80% a side (0.0080).
            These are the exact numbers given for Anthony's fee idea.
            Entry side: maker for a limit fill, taker for a market fill.
            Exit side: maker only for a goal fill when the exit is the
            limit goal; taker for stop/time exits and for all market
            exits.  Both sides are booked as a percent of the $1,000
            order (entry notional), the same way the contest cost is.
  contest : 0.08% round trip (0.0008), booked as 0.04% a side.  Same cost
            as every earlier test in this study.

45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts),
$1,000 order, target $1,120, floor $970, pass = target before any floor
touch.  Unseen days allow 8 starts (days 0..35) for the winner check.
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
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_maker_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_MAKER_ROCKY_REPORT.md"

N_TUNED = 224
N_UNSEEN = 39
UNSEEN_START = 224
HOLD = 90
G_PCT = 5.0
STOP_PCT = 2.0
COST_RT = 0.0008
ORDER_USD = 1000.0
MAKER = 0.0040
TAKER = 0.0080
WAITS = (1, 2, 5, 10)
DT_TUNED = datetime(2026, 1, 1, tzinfo=timezone.utc)
DT_UNSEEN = datetime(2026, 8, 13, tzinfo=timezone.utc)

ENTRY_LABELS = {
    "market": "Market at next open (baseline)",
    "limit_push_1m": "Limit at push, wait 1m",
    "limit_push_2m": "Limit at push, wait 2m",
    "limit_push_5m": "Limit at push, wait 5m",
    "limit_push_10m": "Limit at push, wait 10m",
}
EXIT_LABELS = {
    "market_exit": "Market exits (goal/stop/time)",
    "limit_goal_exit": "Goal limit exit (stop/time market)",
}
ENTRY_ORDER = ["market", "limit_push_1m", "limit_push_2m", "limit_push_5m",
               "limit_push_10m"]
EXIT_ORDER = ["market_exit", "limit_goal_exit"]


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


def _trade_metrics(gross, worst_gross, outcome, entry_kind, exit_kind):
    fee_entry = TAKER if entry_kind == "market" else MAKER
    if exit_kind == "limit_goal_exit":
        fee_exit = MAKER if outcome == "goal" else TAKER
    else:
        fee_exit = TAKER
    fee = {
        "net_pct": round((gross - fee_entry - fee_exit) * 100.0, 6),
        "worst_pct": round((worst_gross - fee_entry - fee_exit) * 100.0, 6),
        "fee_entry_pct": round(fee_entry * 100.0, 4),
        "fee_exit_pct": round(fee_exit * 100.0, 4),
        "fee_rt_pct": round((fee_entry + fee_exit) * 100.0, 4),
    }
    contest = {
        "net_pct": round((gross - COST_RT) * 100.0, 6),
        "worst_pct": round((worst_gross - COST_RT) * 100.0, 6),
        "fee_entry_pct": round(COST_RT / 2.0 * 100.0, 4),
        "fee_exit_pct": round(COST_RT / 2.0 * 100.0, 4),
        "fee_rt_pct": round(COST_RT * 100.0, 4),
    }
    return fee, contest


def make_trade(arr, ent_t, sig_idx, entry_bar, entry_px, entry_kind, exit_kind,
               trigger_close):
    """One trade: entry at entry_px on entry_bar, exits scan from entry_bar+1."""
    n = len(arr["C"])
    Hh = arr["H"]; Ll = arr["L"]; Cc = arr["C"]
    idx0 = entry_bar + 1
    idx1 = min(idx0 + HOLD, n)
    M = idx1 - idx0
    if M <= 0:
        return None
    hh = Hh[idx0:idx1]; ll = Ll[idx0:idx1]; cc = Cc[idx0:idx1]
    cap = M - 1
    stop_px = entry_px * (1.0 - STOP_PCT / 100.0)
    goal_px = entry_px * (1.0 + G_PCT / 100.0)
    hs = ll <= stop_px
    hg = hh >= goal_px
    si = int(np.argmax(hs)) if hs.any() else M
    gi = int(np.argmax(hg)) if hg.any() else M
    if si <= cap and si <= gi:
        off = si; exit_px = stop_px; oc = "stop"
    elif gi <= cap and gi < si:
        off = gi; exit_px = goal_px; oc = "goal"
    else:
        off = cap; exit_px = float(cc[cap]); oc = "time"
    exit_bar = idx0 + off
    gross = exit_px / entry_px - 1.0
    lowest = float(np.min(ll[:off + 1]))
    worst_gross = min(gross, lowest / entry_px - 1.0)
    fee, contest = _trade_metrics(gross, worst_gross, oc, entry_kind, exit_kind)
    return {
        "signal_idx": int(sig_idx),
        "signal_entry_t": int(ent_t),
        "trigger_bar": int(ent_t) - 1,
        "trigger_close": float(trigger_close),
        "entry_kind": entry_kind,
        "exit_kind": exit_kind,
        "fill_bar": int(entry_bar),
        "entry_t": int(ent_t),
        "entry_bar": int(entry_bar),
        "entry_minute": int(entry_bar),
        "entry_px": float(entry_px),
        "entry_fill_px": float(entry_px),
        "exit_bar": int(exit_bar),
        "exit_minute": int(exit_bar),
        "exit_base_px": float(exit_px),
        "outcome": oc,
        "gross_pct": round(gross * 100.0, 6),
        "worst_gross_pct": round(worst_gross * 100.0, 6),
        "entry_day": int(entry_bar // 1440),
        "exit_day": int(exit_bar // 1440),
        "entry_hour_utc": int((entry_bar % 1440) // 60),
        "fee": fee,
        "contest": contest,
    }


def build_entry_rows(arr, ent_t, entry, exit_kind, days):
    """All raw signals for one entry variant.  Empty fill_bar = miss."""
    n = days * 1440
    Oo = arr["O"]; Ll = arr["L"]; Cc = arr["C"]
    V = arr["valid"]
    out = []
    for idx, te in enumerate(ent_t):
        te = int(te)
        trig = float(Cc[te - 1])
        if entry == "market":
            if te >= n or not V[te] or not np.isfinite(Oo[te]) or Oo[te] <= 0:
                out.append({"signal_idx": idx, "signal_entry_t": te,
                            "trigger_close": trig, "fill_bar": None})
                continue
            tr = make_trade(arr, te, idx, te, float(Oo[te]), "market", exit_kind, trig)
            out.append(tr if tr is not None else {
                "signal_idx": idx, "signal_entry_t": te,
                "trigger_close": trig, "fill_bar": None})
            continue
        wait = int(entry.split("_")[-1].rstrip("m"))
        fbar = None
        open_below = 0
        for fb in range(te, min(te + wait, n)):
            if not V[fb]:
                continue
            if Ll[fb] <= trig:
                fbar = fb
                if Oo[fb] < trig:
                    open_below = 1
                break
        if fbar is None:
            out.append({"signal_idx": idx, "signal_entry_t": te,
                        "trigger_close": trig, "fill_bar": None,
                        "limit_px": trig})
            continue
        tr = make_trade(arr, te, idx, fbar, trig, "limit", exit_kind, trig)
        if tr is None:
            out.append({"signal_idx": idx, "signal_entry_t": te,
                        "trigger_close": trig, "fill_bar": None,
                        "limit_px": trig})
            continue
        tr["limit_px"] = trig
        tr["open_below_limit"] = open_below
        tr["fill_on_next_bar"] = int(fbar == te)
        tr["wait_used"] = int(fbar - te + 1)
        tr["fill_bar_low_le_stop"] = int(
            Ll[fbar] <= trig * (1.0 - STOP_PCT / 100.0))
        tr["fill_bar_high_ge_goal"] = int(
            arr["H"][fbar] >= trig * (1.0 + G_PCT / 100.0))
        out.append(tr)
    return out


def select_day0(rows, ent_t):
    """One position at a time on the raw signal stream from day 0."""
    fills = []
    misses = []
    skipped = []
    last_exit = -1
    for r in rows:
        te = int(ent_t[r["signal_idx"]])
        if te < last_exit:
            skipped.append(r["signal_idx"])
            continue
        if r["fill_bar"] is None:
            misses.append(r["signal_idx"])
            continue
        fills.append(r)
        last_exit = r["exit_bar"]
    fills.sort(key=lambda z: (z["entry_minute"], z["signal_idx"]))
    return fills, misses, skipped


def regime_view(rows, regime):
    out = []
    for r in rows:
        if r.get("fill_bar") is None:
            continue
        d = dict(r)
        d["net_pct_base"] = r[regime]["net_pct"]
        d["worst_base_pct"] = r[regime]["worst_pct"]
        out.append(d)
    out.sort(key=lambda z: (z["entry_minute"], z["signal_idx"]))
    return out


def tape_stats(fills, regime, dt):
    if not fills:
        return {"trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
                "total_net_usd": 0.0, "mean_net_pct": 0.0, "mean_net_usd": 0.0,
                "avg_win_usd": 0.0, "avg_loss_usd": 0.0,
                "biggest_win_usd": 0.0, "biggest_loss_usd": 0.0,
                "final_balance": 1000.0, "worst_balance": 1000.0,
                "outcomes": {}, "trades_list": []}
    view = regime_view(fills, regime)
    w = C.walk(view, start=1000.0, target=1e18, floor=-1e18, slot=ORDER_USD,
               risk_pct=0.05, stop_pct=STOP_PCT / 100.0, depth=False,
               cap_slot=True)
    recs = w["trades"]
    pnls = [r["pnl_usd"] for r in recs]
    nets = [r["net_pct"] for r in recs]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    tl = []
    for i, (src, rec) in enumerate(zip(fills, recs)):
        tl.append({
            "trade_no": i + 1,
            "signal_idx": int(src["signal_idx"]),
            "entry_date": _date(dt, int(src["entry_day"])),
            "entry_bar": int(src["entry_bar"]),
            "entry_day": int(src["entry_day"]),
            "entry_px": round(float(src["entry_fill_px"]), 6),
            "trigger_close": round(float(src["trigger_close"]), 6),
            "exit_date": _date(dt, int(src["exit_day"])),
            "exit_day": int(src["exit_day"]),
            "exit_bar": int(src["exit_bar"]),
            "exit_px": round(float(src["exit_base_px"]), 6),
            "outcome": src["outcome"],
            "gross_pct": src["gross_pct"],
            "fee_entry_pct": src[regime]["fee_entry_pct"],
            "fee_exit_pct": src[regime]["fee_exit_pct"],
            "fee_rt_pct": src[regime]["fee_rt_pct"],
            "net_pct": round(float(rec["net_pct"]), 4),
            "pnl_usd": round(float(rec["pnl_usd"]), 4),
            "balance_before": round(float(rec["balance_before"]), 4),
            "worst_mark_usd": round(float(rec["worst_mark_usd"]), 4),
            "balance_after": round(float(rec["balance_after"]), 4),
        })
    return {
        "trades": len(recs),
        "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / len(recs), 4),
        "total_net_usd": round(sum(pnls), 2),
        "mean_net_pct": round(float(np.mean(nets)), 4),
        "mean_net_usd": round(float(np.mean(pnls)), 2),
        "avg_win_usd": round(float(np.mean(wins)), 2) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean(losses)), 2) if losses else 0.0,
        "biggest_win_usd": round(float(max(wins)), 2) if wins else 0.0,
        "biggest_loss_usd": round(float(min(losses)), 2) if losses else 0.0,
        "final_balance": w["final_balance"],
        "worst_balance": w["worst_balance"],
        "outcomes": dict(collections.Counter(t["outcome"] for t in fills)),
        "fee_paid_usd": round(sum(
            ORDER_USD * (t["fee_entry_pct"] + t["fee_exit_pct"]) / 100.0
            for t in tl), 2),
        "trades_list": tl,
    }


def judge_starts(fills, regime, start_days, dt):
    rows = []
    for s in start_days:
        sm = int(s) * 1440
        seq = H.select_seq(regime_view(fills, regime), sm)
        if not seq:
            rows.append({"start_day": int(s), "pass": False,
                         "result": "FAIL_no_trades", "days": None,
                         "worst_balance": 1000.0, "final_balance": 1000.0,
                         "floor_touch": None, "trades_executed": 0})
            continue
        w = C.walk(seq, start=1000.0, target=1120.0, floor=970.0, slot=ORDER_USD,
                   risk_pct=0.05, stop_pct=STOP_PCT / 100.0, depth=False,
                   cap_slot=True)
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
    }


def missed_market(arr, ent_t, miss_idx, exit_kind, dt):
    """What the missed signals would have done at market next open."""
    out = []
    for idx in miss_idx:
        te = int(ent_t[idx])
        trig = float(arr["C"][te - 1])
        tr = make_trade(arr, te, idx, te, float(arr["O"][te]), "market",
                        exit_kind, trig)
        if tr is None:
            continue
        out.append({
            "signal_idx": int(idx),
            "entry_date": _date(dt, int(te // 1440)),
            "entry_bar": te,
            "entry_px": round(float(arr["O"][te]), 6),
            "trigger_close": round(trig, 6),
            "outcome": tr["outcome"],
            "gross_pct": tr["gross_pct"],
            "fee_net_pct": tr["fee"]["net_pct"],
            "fee_pnl_usd": round(ORDER_USD * tr["fee"]["net_pct"] / 100.0, 2),
            "contest_net_pct": tr["contest"]["net_pct"],
            "contest_pnl_usd": round(ORDER_USD * tr["contest"]["net_pct"] / 100.0, 2),
        })
    fee_wins = sum(1 for x in out if x["fee_pnl_usd"] > 0)
    return {
        "count": len(out),
        "fee_wins": fee_wins, "fee_losses": len(out) - fee_wins,
        "fee_net_usd": round(sum(x["fee_pnl_usd"] for x in out), 2),
        "fee_mean_usd": round(float(np.mean([x["fee_pnl_usd"] for x in out])), 2) if out else 0.0,
        "contest_wins": sum(1 for x in out if x["contest_pnl_usd"] > 0),
        "contest_net_usd": round(sum(x["contest_pnl_usd"] for x in out), 2),
        "trades": out,
    }


def filled_at_market(arr, ent_t, fills, exit_kind):
    """The filled limit signals bought at market next open instead."""
    fees = []
    contests = []
    for r in fills:
        te = int(ent_t[r["signal_idx"]])
        trig = float(arr["C"][te - 1])
        tr = make_trade(arr, te, r["signal_idx"], te, float(arr["O"][te]),
                        "market", exit_kind, trig)
        if tr is None:
            continue
        fees.append(tr["fee"]["net_pct"] * ORDER_USD / 100.0)
        contests.append(tr["contest"]["net_pct"] * ORDER_USD / 100.0)
    return {"fee_net_usd": round(sum(fees), 2),
            "contest_net_usd": round(sum(contests), 2),
            "trades": len(fees)}


def variant_picture(arr, ent_t, rows, exit_kind, regime, starts_t, starts_u,
                    arr_u, ent_u, rows_u, dt_u, dt=DT_TUNED):
    fills, misses, skipped = select_day0(rows, ent_t)
    fills_u, misses_u, skipped_u = select_day0(rows_u, ent_u)
    raw_fills_sorted = regime_view(rows, regime)
    tape = tape_stats(fills, regime, dt)
    j45 = judge_starts(rows, regime, starts_t, dt)
    tape_u = tape_stats(fills_u, regime, dt_u)
    j8 = judge_starts(rows_u, regime, starts_u, dt_u)
    mm = missed_market(arr, ent_t, misses, exit_kind, dt)
    fm = filled_at_market(arr, ent_t, fills, exit_kind)
    out = {
        "fills": len(fills),
        "misses": len(misses),
        "skipped_position_open": len(skipped),
        "raw_signals": len(rows),
        "raw_fills": len(raw_fills_sorted),
        "fill_rate": (round(len(fills) / (len(fills) + len(misses)), 4)
                      if (len(fills) + len(misses)) else 0.0),
        "tuned": tape,
        "judge_45_start": j45,
        "unseen": {"tape": tape_u, "judge_8_start": j8},
        "missed_market": mm,
        "filled_at_market": fm,
        "unseen_fills": len(fills_u),
        "unseen_misses": len(misses_u),
        "unseen_skipped": len(skipped_u),
    }
    if regime == "fee":
        # Limit mechanics only matter for limit entries; keep small summary.
        lim = [r for r in fills if r.get("entry_kind") == "limit"]
        if lim:
            out["limit_stats"] = {
                "fills_on_first_bar": sum(1 for r in lim if r.get("fill_on_next_bar")),
                "open_below_limit": sum(1 for r in lim if r.get("open_below_limit")),
                "fill_bar_low_le_stop": sum(1 for r in lim if r.get("fill_bar_low_le_stop")),
                "fill_bar_high_ge_goal": sum(1 for r in lim if r.get("fill_bar_high_ge_goal")),
                "mean_wait_bars": round(float(np.mean([r["wait_used"] for r in lim])), 2),
            }
    return out


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def usd_signed(x):
    return ("-$" if x < 0 else "+$") + f"{abs(x):,.2f}"


def build_report(doc):
    L = []
    V = doc["variants"]
    order = doc["variant_order"]

    def table(regime):
        rows = ["| Entry | Exit | Fills | Misses | Win % | Net $ (tuned) | 45-start passes | Median days | Floor touches | Unseen net $ |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for key in order:
            v = V[key]
            p = v[regime]; t = p["tuned"]; j = p["judge_45_start"]
            u = p["unseen"]["tape"]
            med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
            rows.append(
                f"| {ENTRY_LABELS[v['entry']]} | {EXIT_LABELS[v['exit']]} | "
                f"{p['fills']} | {p['misses']} | {100 * t['win_rate']:.1f} | "
                f"{fmt_money(t['total_net_usd'])} | {j['pass_n']}/{j['starts']} | "
                f"{med} | {j['floor_touches']} | {fmt_money(u['total_net_usd'])} |")
        return rows

    L.append("# AVAXUSD dip — maker orders at the push price on the 90-minute rule (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.")
    L.append("- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, one position, $1,000 order, goal +5%, stop -2%, hold 90 minutes, stop wins same-bar ties. Market entry at the next 1m open is the baseline. Holdout days 92-122 are never read.")
    L.append("- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC, 39 days), loaded as its own slice. Unseen is a net check: the 8-start judge on 39 days cannot reach the median pass time, so all unseen rows pass 0/8.")
    L.append("- 45-start judge: fresh $1,000 every 5th day (days 0..220; 45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. The judge runs on all fills of the raw signal stream, re-picked per start day.")
    L.append("- Entry rules. Market baseline buys at the open of the bar after the trigger close. The push price is the trigger close (the turn-up bar close). A resting buy limit at the push price is placed when that bar closes and stays live for the next 1, 2, 5 or 10 one-minute bars. It fills if a bar low trades at or below the push price. The fill is booked at the push price even if the bar opens below it (conservative). Exits scan from the bar after the fill bar. No fill in the window = miss, and the signal is skipped. A new signal cancels an older unfilled order. A signal that arrives while a filled trade is open is skipped.")
    L.append("- Exit rules. Market exits: goal, stop and the 90-minute time exit all at market. Goal limit exit: a resting sell limit at +5% (maker when it fills); the stop and the 90-minute time exit stay at market. The goal limit is booked as filled when a bar high reaches +5%.")
    L.append("- Fee picture (real Kraken fees as given for this test): **maker 0.40% a side (0.0040), taker 0.80% a side (0.0080)**. I used exactly these numbers because the request gives them; the project has no maker/taker fee table, and I did not check them against Kraken's public fee page. The entry side is maker for a limit fill and taker for a market fill. The exit side is maker only for a goal fill under the goal limit exit; stop and time exits and all market exits are taker. Both sides are booked as a percent of the $1,000 order (entry notional), the same way the contest cost is.")
    L.append("- Contest picture: **0.08% round trip (0.0008), booked as 0.04% a side**, the same cost as every earlier test in this study. The two tables use the same fills, misses, exits and prices. Only the fee differs. Do not mix the two tables.")
    L.append("")

    L.append("## 1. Fee table — real Kraken fee picture (maker 0.40% a side, taker 0.80% a side)")
    L.append("")
    L.extend(table("fee"))
    L.append("")
    L.append("- Net $ is on filled trades only, in the day-0 $1,000 walk ($1,000 order). Win % counts filled trades with net > 0 after the fee. Misses count signals whose limit did not fill in the window while the book was flat. Skipped signals (position open) and the limit mechanics are in the JSON.")
    L.append("")

    L.append("## 2. Contest table — contest cost picture (0.08% round trip, 0.04% a side)")
    L.append("")
    L.extend(table("contest"))
    L.append("")
    L.append("- Same fills, misses and exits as table 1; only the cost is the contest 0.08% round trip. The market / market row matches the 90-minute exit row of the exit sweep: $309.57 tuned, 31/45 passes, unseen $56.53.")
    L.append("")

    # 3. Missed entries.
    L.append("## 3. Missed entries: what market would have done")
    L.append("")
    L.append("| Entry | Fills | Misses | Skipped (in position) | Fill rate | Missed at market, fee $ (market exits) | Missed winners/losers | Missed at market, fee $ (goal limit exit) | Missed at market, contest $ (market exits) |")
    L.append("|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for entry in ENTRY_ORDER:
        v = V[f"{entry}__market_exit"]
        p = v["fee"]
        vm = v["contest"]
        mm = p["missed_market"]
        mm2 = V[f"{entry}__limit_goal_exit"]["fee"]["missed_market"]
        mmc = vm["missed_market"]
        L.append(f"| {ENTRY_LABELS[entry]} | {p['fills']} | {p['misses']} | "
                 f"{p['skipped_position_open']} | {100 * p['fill_rate']:.1f}% | "
                 f"{fmt_money(mm['fee_net_usd'])} | {mm['fee_wins']}/{mm['fee_losses']} | "
                 f"{fmt_money(mm2['fee_net_usd'])} | {fmt_money(mmc['contest_net_usd'])} |")
    L.append("")
    L.append("- Missed market $ is the sum of each missed signal bought at the next 1m open and run with the same exit rule and fee picture ($1,000 order). Positive = the missed entries would have made money, so the miss cost the rule that amount. Negative = the miss avoided a loss.")
    lim_mech = V["limit_push_1m__market_exit"]["fee"].get("limit_stats", {})
    for entry in ("limit_push_1m", "limit_push_2m", "limit_push_5m", "limit_push_10m"):
        v = V[f"{entry}__market_exit"]["fee"]
        ls = v.get("limit_stats", {})
        L.append(f"- {ENTRY_LABELS[entry]}: {v['fills']} fills, {v['misses']} misses, "
                 f"{v['skipped_position_open']} skipped; {ls.get('fills_on_first_bar', 0)} filled on the first bar, "
                 f"{ls.get('open_below_limit', 0)} bars opened below the push, mean wait {ls.get('mean_wait_bars', 0):.2f} bars; "
                 f"fill bars whose low also traded to -2%: {ls.get('fill_bar_low_le_stop', 0)}; "
                 f"fill bars whose high also reached +5%: {ls.get('fill_bar_high_ge_goal', 0)}.")
    L.append("")

    # 4. Fee saving vs miss cost and missed goals.
    L.append("## 4. Does the maker fee saving beat the cost of missed entries and missed goals? (real Kraken fee)")
    L.append("")
    base_fee = V["market__market_exit"]["fee"]
    bf = base_fee["tuned"]
    L.append(f"- Baseline at real fees (market entry, market exits: taker 0.80% + 0.80% = 1.60% round trip): "
             f"{bf['trades']} trades, net ${bf['total_net_usd']:.2f}, win rate {100 * bf['win_rate']:.1f}%, "
             f"{base_fee['judge_45_start']['pass_n']}/45 passes, {base_fee['judge_45_start']['floor_touches']} floor touches, "
             f"unseen ${base_fee['unseen']['tape']['total_net_usd']:.2f}. Fee paid ${bf['fee_paid_usd']:.2f}.")
    L.append("")
    L.append("| Entry | Exit | Fills | Goal exits | Maker-side fee saved vs baseline $ | Stop/time exits: taker fee above maker $ | Missed entries at market, fee $ | Net $ (fee) | vs baseline $ |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for key in order:
        v = V[key]; p = v["fee"]; t = p["tuned"]
        ent = v["entry"]; ex = v["exit"]
        n_goal = t["outcomes"].get("goal", 0)
        n_ng = t["trades"] - n_goal
        # Maker-side fee saving vs market/market baseline:
        # entry side: 0.40% of $1,000 on each fill using a limit entry.
        save = 0.0
        if ent != "market":
            save += MAKER * 0  # entry saving counted below
            save += ORDER_USD * (TAKER - MAKER) * t["trades"]
        if ex == "limit_goal_exit":
            save += ORDER_USD * (TAKER - MAKER) * n_goal
        ng_cost = (ORDER_USD * (TAKER - MAKER) * n_ng) if ex == "limit_goal_exit" else 0.0
        mm = p["missed_market"]
        ng_txt = fmt_money(ng_cost) if ex == "limit_goal_exit" else "-"
        L.append(f"| {ENTRY_LABELS[ent]} | {EXIT_LABELS[ex]} | {t['trades']} | {n_goal} | "
                 f"{fmt_money(save)} | {ng_txt} | {fmt_money(mm['fee_net_usd'])} | "
                 f"{fmt_money(t['total_net_usd'])} | {t['total_net_usd'] - bf['total_net_usd']:+.2f} |")
    L.append("")
    L.append("- Maker-side fee saved vs baseline = entry saving of $4.00 per filled trade when the entry is a limit (0.80% taker to 0.40% maker on $1,000) plus $4.00 per goal exit when the exit is the goal limit. Stop/time exits: taker fee above maker = $4.00 per stop/time exit that the goal limit exit still pays at the 0.80% taker rate (the exit fee it cannot save when the goal is missed). This column is shown only for goal limit exit rows.")
    L.append("")
    L.append(doc["fee_verdict"])
    L.append("")
    L.append("Missed signals at market (fee picture, market exits):")
    for entry in ENTRY_ORDER[1:]:
        mm = V[f"{entry}__market_exit"]["fee"]["missed_market"]
        if mm["count"] == 0:
            L.append(f"- {ENTRY_LABELS[entry]}: no misses.")
            continue
        parts = [f"{x['entry_date']} {x['outcome']} {x['fee_pnl_usd']:+.2f}" for x in mm["trades"]]
        L.append(f"- {ENTRY_LABELS[entry]}: {mm['count']} misses, market fee net ${mm['fee_net_usd']:.2f} ({'; '.join(parts)}).")
    L.append("")

    # 5. Winner and unseen check.
    L.append("## 5. Winner in each picture and the unseen check")
    L.append("")
    for regime, title in (("fee", "Fee picture"), ("contest", "Contest picture")):
        ranked = sorted(order, key=lambda k: (V[k][regime]["judge_45_start"]["pass_n"],
                                              V[k][regime]["tuned"]["total_net_usd"]), reverse=True)
        w = V[ranked[0]]; p = w[regime]
        t = p["tuned"]; j = p["judge_45_start"]; u = p["unseen"]["tape"]; j8 = p["unseen"]["judge_8_start"]
        med_txt = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        L.append(f"- **{title} winner** (45-start passes, then net): {ENTRY_LABELS[w['entry']]} + {EXIT_LABELS[w['exit']]}. "
                 f"Tuned: {p['fills']} fills, {p['misses']} misses, net ${t['total_net_usd']:.2f}, win {100 * t['win_rate']:.1f}%, "
                 f"{j['pass_n']}/45 passes, median {med_txt} days, "
                 f"floor touches {j['floor_touches']}, worst balance ${t['worst_balance']:.2f}. "
                 f"Unseen: {u['trades']} trades ({p['unseen_fills']} fills, {p['unseen_misses']} misses), net ${u['total_net_usd']:.2f}, "
                 f"win {100 * u['win_rate']:.1f}%, worst balance ${u['worst_balance']:.2f}, 8-start judge {j8['pass_n']}/8 passes, "
                 f"floor touches {j8['floor_touches']}, min worst balance ${j8['min_worst_balance']:.2f}.")
    L.append("")
    L.append("- The fee winner is the least-bad row: it loses money on the tuned tape and on the unseen days, so the fee ranking does not show a working edge.")
    L.append("")
    L.append(doc["recommendation"])
    L.append("")

    L.append("## Limits")
    L.append("")
    L.append("- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.")
    L.append("- 1m OHLC bars cannot show the order inside a minute. A limit fill is booked at the push price even when the bar opens below it (conservative: 17-18 fills per limit row came on bars that opened below the push, so a real fill at the open would be a little better). A goal limit fill is booked when the bar high reaches +5%; a real queue could miss that fill, which would hurt the goal limit rows. Exits scan from the bar after the entry bar, the same convention as the base rule. One fill bar in each limit row also traded to the -2% stop inside the entry minute; the stop is not counted inside the fill bar.")
    L.append("- Fees are flat per-side percents on the $1,000 order, as given for this test. They are not checked against Kraken's current fee schedule, and no spread or market depth is modelled.")
    L.append("- The 48 tuned signals give 30-33 filled trades; single trades move the results. The fee picture is negative on every row, so the ranking there shows the least-bad row, not a working edge.")
    L.append("- Unseen slice is 39 days (12 raw signals, 8-10 trades). A single trade moves the unseen net a lot.")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_maker_rocky.json`, `sequence_avaxdip_maker_2026_12_21.py`, this report.")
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

    variants = {}
    variant_order = []
    for entry in ENTRY_ORDER:
        for exit_kind in EXIT_ORDER:
            key = f"{entry}__{exit_kind}"
            rows_t = build_entry_rows(arr_t, et_t, entry, exit_kind, N_TUNED)
            rows_u = build_entry_rows(arr_u, et_u, entry, exit_kind, N_UNSEEN)
            fee_pic = variant_picture(arr_t, et_t, rows_t, exit_kind, "fee",
                                      starts_t, starts_u, arr_u, et_u, rows_u, DT_UNSEEN)
            con_pic = variant_picture(arr_t, et_t, rows_t, exit_kind, "contest",
                                      starts_t, starts_u, arr_u, et_u, rows_u, DT_UNSEEN)
            variants[key] = {"entry": entry, "exit": exit_kind,
                             "fee": fee_pic, "contest": con_pic}
            variant_order.append(key)
            ft = fee_pic["tuned"]; fj = fee_pic["judge_45_start"]; fu = fee_pic["unseen"]["tape"]
            ct = con_pic["tuned"]; cj = con_pic["judge_45_start"]; cu = con_pic["unseen"]["tape"]
            print(f"{key:34s} fills={fee_pic['fills']:2d} miss={fee_pic['misses']:2d} "
                  f"| FEE net=${ft['total_net_usd']:8.2f} win={100*ft['win_rate']:4.1f}% pass={fj['pass_n']:2d} floor={fj['floor_touches']:2d} unseen=${fu['total_net_usd']:7.2f} "
                  f"| CONTEST net=${ct['total_net_usd']:7.2f} win={100*ct['win_rate']:4.1f}% pass={cj['pass_n']:2d} floor={cj['floor_touches']} unseen=${cu['total_net_usd']:6.2f}",
                  flush=True)

    # Cross-checks: contest market entry + market exit = 90-minute base.
    base_c = variants["market__market_exit"]["contest"]
    bc = base_c["tuned"]; bj = base_c["judge_45_start"]; bu = base_c["unseen"]["tape"]
    assert bc["trades"] == 33 and abs(bc["total_net_usd"] - 309.57) < 0.05, bc
    assert abs(bc["worst_balance"] - 996.80) < 0.01, bc["worst_balance"]
    assert bj["pass_n"] == 31 and bj["floor_touches"] == 1 and abs(bj["median_days"] - 76.25) < 0.05, bj
    assert bu["trades"] == 8 and abs(bu["total_net_usd"] - 56.53) < 0.05 and abs(bu["worst_balance"] - 992.76) < 0.01, bu
    # Cross-check the fee formula on market/market: contest net minus $15.20 per trade.
    base_f = variants["market__market_exit"]["fee"]
    bf = base_f["tuned"]
    assert abs((bc["total_net_usd"] - bf["total_net_usd"]) - 15.20 * bc["trades"]) < 0.05, (bc["total_net_usd"], bf["total_net_usd"])
    # Count check for limit entries.
    for entry in ENTRY_ORDER[1:]:
        for ex in EXIT_ORDER:
            p = variants[f"{entry}__{ex}"]["fee"]
            assert p["fills"] + p["misses"] + p["skipped_position_open"] == len(et_t), (entry, ex, p["fills"], p["misses"], p["skipped_position_open"])
    print("cross-checks base 90m contest + fee formula + count checks: OK", flush=True)

    # Winner in each picture.
    def rank_key(regime, key):
        j = variants[key][regime]["judge_45_start"]
        t = variants[key][regime]["tuned"]
        return (j["pass_n"], t["total_net_usd"],
                -(j["median_days"] if j["median_days"] is not None else 1e18))

    win_fee = max(variant_order, key=lambda k: rank_key("fee", k))
    win_con = max(variant_order, key=lambda k: rank_key("contest", k))
    print("fee winner:", win_fee, "| contest winner:", win_con, flush=True)

    # Matched counterfactual: same signals bought at market and exited at market (fee).
    mm_rows = build_entry_rows(arr_t, et_t, "market", "market_exit", N_TUNED)
    mm_map = {r["signal_idx"]: ORDER_USD * r["fee"]["net_pct"] / 100.0
              for r in mm_rows if r.get("fill_bar") is not None}
    for key in variant_order:
        v = variants[key]
        fills_key = [r for r in (build_entry_rows(arr_t, et_t, v["entry"], v["exit"], N_TUNED))]
        fday, _m, _s = select_day0(fills_key, et_t)
        matched = round(sum(mm_map[r["signal_idx"]] for r in fday), 2)
        v["fee"]["matched_market_market"] = {
            "trades": len(fday),
            "fee_net_usd": matched,
            "fee_net_usd_wins": sum(1 for r in fday if mm_map[r["signal_idx"]] > 0),
        }

    # Fee verdict numbers (fee picture, market baseline).
    bf_net = bf["total_net_usd"]
    fee_rows = []
    for key in variant_order:
        v = variants[key]["fee"]
        t = v["tuned"]
        fee_rows.append((key, t["total_net_usd"], t["outcomes"].get("goal", 0),
                         v["missed_market"]["fee_net_usd"]))
    best_fee_key = win_fee
    bpf = variants[best_fee_key]["fee"]
    best_fee_net = bpf["tuned"]["total_net_usd"]
    best_fee_goals = bpf["tuned"]["outcomes"].get("goal", 0)
    best_fee_fills = bpf["fills"]
    best_fee_ng = best_fee_fills - best_fee_goals
    best_fee_mm = bpf["matched_market_market"]
    best_fee_miss = bpf["missed_market"]
    any_positive_fee = any(net > 0 for _k, net, _g, _m in fee_rows)
    # Component comparison on a common basis: market entry + market exit baseline vs
    # market entry + goal limit exit (no entry misses), and vs limit 1m + goal limit exit.
    entry_saving_per = ORDER_USD * (TAKER - MAKER)
    goal_saving_per = ORDER_USD * (TAKER - MAKER)

    def _out_txt(oc):
        return ", ".join(f"{v} {k}" for k, v in sorted(oc.items(), key=lambda kv: (-kv[1], kv[0])))

    all_unseen_negative = all(variants[k]["fee"]["unseen"]["tape"]["total_net_usd"] < 0
                              for k in variant_order)
    vs_matched = best_fee_net - best_fee_mm["fee_net_usd"]
    total_save = entry_saving_per * best_fee_fills + goal_saving_per * best_fee_goals
    price_cost = total_save - vs_matched
    ng_fee_unclaimed = goal_saving_per * best_fee_ng
    best_oc = bpf["tuned"]["outcomes"]
    ng_out = {k: v for k, v in best_oc.items() if k != "goal"}
    open_below = bpf.get("limit_stats", {}).get("open_below_limit", 0)
    fee_verdict = (
        f"**Verdict at the real Kraken fee: no.** With maker 0.40% / taker 0.80% a side, every row of table 1 loses money on the tuned tape"
        + (" and on the unseen days." if all_unseen_negative else ".") + " "
        f"Baseline (market in, market out: taker 0.80% + 0.80% = 1.60% round trip): {bf['trades']} trades ({_out_txt(bf['outcomes'])}), fees ${bf['fee_paid_usd']:.2f}, net {usd_signed(bf_net)}, win rate {100 * bf['win_rate']:.1f}%, {base_f['judge_45_start']['pass_n']}/45 passes, floor touches {base_f['judge_45_start']['floor_touches']}, unseen {usd_signed(base_f['unseen']['tape']['total_net_usd'])}. "
        f"Best fee row: {ENTRY_LABELS[variants[best_fee_key]['entry']]} + {EXIT_LABELS[variants[best_fee_key]['exit']]}: {best_fee_fills} fills, {best_fee_miss['count']} misses, net {usd_signed(best_fee_net)}, {bpf['judge_45_start']['pass_n']}/45 passes, floor touches {bpf['judge_45_start']['floor_touches']}, unseen {usd_signed(bpf['unseen']['tape']['total_net_usd'])} ({bpf['unseen_fills']} fills, {bpf['unseen_misses']} misses). That is {usd_signed(best_fee_net - bf_net)} against the baseline, and still a loss on both tapes. "
        f"Maker saving on those fills: ${total_save:.2f} of fee (${entry_saving_per:.2f} x {best_fee_fills} limit entries = ${entry_saving_per * best_fee_fills:.2f}, plus ${goal_saving_per:.2f} x {best_fee_goals} goal exits = ${goal_saving_per * best_fee_goals:.2f}). "
        f"The same {best_fee_fills} signals bought and exited at market would net {usd_signed(best_fee_mm['fee_net_usd'])} at the fee, so the maker orders add {usd_signed(vs_matched)} on those signals; fill price and exit timing take back ${price_cost:.2f} ({open_below} of {best_fee_fills} fills came on bars that opened below the push and are booked at the push price). "
        f"Missing goals: only {best_fee_goals} of {best_fee_fills} exits reached +5% for the maker sell; the other {best_fee_ng} exits ({_out_txt(ng_out)}) still pay the 0.80% taker fee, leaving ${ng_fee_unclaimed:.2f} of exit-fee saving unclaimed. "
        f"Missing entries: the {best_fee_miss['count']} missed signals would have netted {usd_signed(best_fee_miss['fee_net_usd'])} at market with the fee (market exits; {best_fee_miss['fee_wins']} winners, {best_fee_miss['fee_losses']} losers) and {usd_signed(best_fee_miss['contest_net_usd'])} under the contest cost. "
        f"Across the four waits the missed entries cost ${variants['limit_push_2m__market_exit']['fee']['missed_market']['fee_net_usd']:.2f} at most (wait 2m) and saved up to ${abs(variants['limit_push_1m__market_exit']['fee']['missed_market']['fee_net_usd']):.2f} (wait 1m) at the real fee, so missed entries are not what sinks the fee rows; the 0.80% taker fee on the non-goal exits is. "
        + ("Plain answer: the maker fee saving does not beat the fee load; no maker row makes money at the real Kraken fee." if not any_positive_fee
           else "Plain answer: maker orders leave at least one positive row, but the saving is small against the fee load.")
    )
    rec = (
        f"**One-line verdict:** At maker 0.40% / taker 0.80% a side, maker orders at the push price do not save the rule: every fee row loses money on both tapes "
        f"(best {usd_signed(best_fee_net)} with limit wait 1m + goal limit exit vs {usd_signed(bf_net)} for plain market in and out), because only {best_fee_goals} exits reach the +5% goal for the maker sell and the other {best_fee_ng} pay the 0.80% taker fee. "
        f"On the contest cost (0.08% round trip), plain market entry + market exit stays the best row "
        f"({variants[win_con]['contest']['judge_45_start']['pass_n']}/45 passes, ${variants[win_con]['contest']['tuned']['total_net_usd']:.2f} tuned, "
        f"${variants[win_con]['contest']['unseen']['tape']['total_net_usd']:.2f} unseen); the limit-at-push rows do worse "
        f"(best limit row ${variants['limit_push_10m__limit_goal_exit']['contest']['tuned']['total_net_usd']:.2f}, "
        f"{variants['limit_push_10m__limit_goal_exit']['contest']['judge_45_start']['pass_n']}/45 passes, floor touches {variants['limit_push_10m__limit_goal_exit']['contest']['judge_45_start']['floor_touches']}, "
        f"unseen ${variants['limit_push_10m__limit_goal_exit']['contest']['unseen']['tape']['total_net_usd']:.2f} at wait 10m and ${variants['limit_push_5m__limit_goal_exit']['contest']['unseen']['tape']['total_net_usd']:.2f} at wait 5m)."
    )

    doc = {
        "format": "scout_sequence_avaxdip_maker_result_v1",
        "kind": "sequence_avaxdip_maker_orders_push_price",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rocky",
        "worker": "Rocky",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "source_report": "SEQUENCE_AVAXDIP_EXITS_ROCKY_REPORT.md",
        "tape": {
            "file": "race_bars_back.npz",
            "coin": "AVAXUSD",
            "tuned": {"start_day": 0, "end_day": 223, "start": "2026-01-01",
                      "end": "2026-08-12", "days": N_TUNED},
            "unseen": {"start_day": UNSEEN_START, "end_day": UNSEEN_START + N_UNSEEN - 1,
                       "start": "2026-08-13", "end": "2026-09-20",
                       "ends_at": "2026-09-21T00:00:00Z", "days": N_UNSEEN,
                       "loaded_as_own_slice": True},
            "holdout_days_92_122_read": False,
        },
        "rule": {
            "entry_baseline": "market at next 1m open after the turn-up close",
            "window_min": 15, "entry_move_pct": 2.5, "pullback_pct": 0.625,
            "goal_pct": G_PCT, "stop_pct": STOP_PCT, "hold_min": HOLD,
            "positions": 1, "order_usd": ORDER_USD,
            "tie_rule": "stop first on same-bar tie",
            "push_price": "trigger close = close of the turn-up bar",
        },
        "fees": {
            "fee_picture": {
                "label": "real Kraken fee picture (as given for Anthony's fee idea)",
                "maker_pct_per_side": 0.40, "maker_per_side": MAKER,
                "taker_pct_per_side": 0.80, "taker_per_side": TAKER,
                "why": "Exact numbers given in the request. The project has no maker/taker fee table; these were not checked against Kraken's public fee page.",
                "entry_side": "maker 0.40% for a limit fill; taker 0.80% for a market fill",
                "exit_side": "maker 0.40% only for a goal fill under the goal limit exit; taker 0.80% for stop/time exits and for all market exits",
                "booking": "percent of the $1,000 order (entry notional); net % = gross % - entry fee % - exit fee %",
            },
            "contest_picture": {
                "label": "contest cost picture",
                "round_trip_pct": 0.08, "round_trip": COST_RT,
                "per_side_pct": 0.04, "per_side": COST_RT / 2.0,
                "booking": "same as every earlier test: gross % - 0.08%",
            },
            "never_mixed": True,
        },
        "method": {
            "entry_market": "buy at open of bar te (next bar after the trigger bar); exits scan from te+1 for 90 bars",
            "entry_limit_at_push": "buy limit at trigger close, live for bars te..te+N-1 (N=1,2,5,10); fill if low <= push; fill price = push (conservative if bar opens below); exits scan from fill_bar+1 for 90 bars; no fill = miss, signal skipped; signal while trade open skipped; new signal cancels older unfilled order",
            "exit_market": "goal +5%, stop -2%, 90-minute time exit at close, all market",
            "exit_limit_goal": "goal +5% as a resting sell limit (booked filled when bar high >= goal); stop -2% and 90-minute time exit at market",
            "judge_45_start": "fresh $1,000 every 5th day (days 0..220; 45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch; judge runs on all fills of the raw signal stream re-picked per start day",
            "unseen": "days 224..262 as own slice; unseen net on day-0 fills; unseen 8-start judge (days 0,5,...,35)",
            "missed_cost": "for every missed signal, a market entry at the next 1m open is simulated with the same exit rule, $1,000 order and the same fee picture; positive = the miss cost the rule that money",
            "winner_rule": "highest 45-start pass count, then highest tuned net, then lowest median days; ranked separately in each fee picture",
        },
        "variant_order": variant_order,
        "variants": variants,
        "winners": {"fee": win_fee, "contest": win_con},
        "fee_verdict": fee_verdict,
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
