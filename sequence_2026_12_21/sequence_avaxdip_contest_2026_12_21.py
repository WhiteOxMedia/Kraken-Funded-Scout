"""AVAXUSD dip contest walk, trade shape, risk size and day spread.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Setup: AVAXUSD dip, W=15 min, X=2.5%, pullback/bounce P=0.25*X=0.625%,
goal 5%, stop 2.5%, hold cap 60 min.  Cost 0.08% round trip charged once on
exit.  Tape: race_bars_back.npz, 224 days (2026-01-01..2026-08-12), same as
the tier/entry/depth check.

Contest walk (same rule as race_grid_core.simulate_contest_sequence):
  - one position at a time; signals in time order; a signal is skipped while
    a trade is still open (AVAX only, one slot per coin).
  - size: risk_mode percent, risk_value = risk_pct, stop = 2.5%:
        notional = min(tier_slot, risk_pct * max(0, balance) / 0.025)
    1k slot = $1,000; 10k/25k/100k slot = $5,000 (race_grid.TIERS).
  - target = tier start * 1.12; floor = tier start * 0.97.
  - floor is checked on the worst mark of the open trade
    (balance + notional * min(0, worst_net - cost)) and on the realised
    balance after each close.  Worst mark uses the lowest low from the bar
    after entry through the exit bar, same window as the exit scan.
  - a pass is balance >= target before any floor touch.  Days = minutes from
    day 0 to the winning close / 1440.
  - 25k and 100k keep the depth fill from the tier check: order qty =
    order_usd / entry_open; the part up to the bar's AVAX volume fills at
    the normal price; the excess fills at the entry bar high (buy) / exit bar
    low (sell).  Volume is AVAXUSD_V from race_bars_back.npz.
  - 1k and 10k use the plain fill (next 1m bar open, exits at level/hold).
  - risk-size test at 1k: 2%, 5%, 10% with the same slot rule; a second
    uncapped sensitivity (notional = risk_pct*balance/0.025, no slot cap) is
    reported to show what the slot cap hides.
  - day spread: realised PnL grouped by UTC exit day for the 1k 5% walk;
    top 3 days and count of days with a trade (entry day) are reported.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_contest_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_CONTEST_RAMBO_REPORT.md"
TAPE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
N_DAYS = 224
STOP_PCT = S.X_PCT / 100.0
TIERS = {
    "1k": dict(start=1000.0, target=1120.0, floor=970.0, slot=1000.0,
               depth=False, slots=1),
    "10k": dict(start=10000.0, target=11200.0, floor=9700.0, slot=5000.0,
                depth=False, slots=2),
    "25k": dict(start=25000.0, target=28000.0, floor=24250.0, slot=5000.0,
                depth=True, slots=5),
    "100k": dict(start=100000.0, target=112000.0, floor=97000.0, slot=5000.0,
                 depth=True, slots=20),
}


def _date(day):
    return (TAPE_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def build_seq(arr):
    raw = S.simulate_detailed(arr, S.W_MIN, S.X_PCT, S.P_FRAC, S.G_PCT,
                              S.H_MIN, S.T_END, 1)
    raw = sorted(raw, key=lambda z: (z["entry_minute"], z["entry_t"]))
    for t in raw:
        i0 = t["entry_t"] + 1
        i1 = t["exit_bar"] + 1
        lo = float(np.min(arr["L"][i0:i1]))
        wg = min(t["gross_base"], lo / t["entry_px"] - 1.0)
        t["worst_base_pct"] = (wg - S.COST_RT) * 100.0
        t["worst_gross"] = wg
        t["entry_day"] = int(t["entry_minute"] // 1440)
        t["exit_day"] = int(t["exit_minute"] // 1440)
        t["entry_hour_utc"] = int((t["entry_minute"] % 1440) // 60)
    seq = []
    last_exit = -1
    for t in raw:
        if t["entry_minute"] < last_exit:
            continue
        seq.append(t)
        last_exit = t["exit_minute"]
    return raw, seq


def load_seq():
    arr, _ = S.load_avax()
    raw, seq = build_seq(arr)
    return arr, raw, seq


def trade_net(t, order_usd, depth):
    """Return (net_pct, worst_net_pct, depth_drag_pct)."""
    base_net = t["net_pct_base"]
    worst = t["worst_base_pct"]
    if not depth:
        return base_net, worst, 0.0
    net = S._fill_net(t, order_usd, True)
    drag = net - base_net
    return net, worst + min(0.0, drag), drag


def walk(seq, start=1000.0, target=1120.0, floor=970.0, slot=1000.0,
         risk_pct=0.05, stop_pct=STOP_PCT, depth=False, cap_slot=True,
         end_day=None):
    balance = float(start)
    worst_bal = float(start)
    peak_equity = float(start)
    max_dd = 0.0
    trades = []
    events = []
    floor_touch = None
    passed = False
    pass_minute = None
    for t in seq:
        if end_day is not None and t["entry_minute"] >= end_day * 1440:
            break
        if cap_slot:
            order = min(float(slot), float(risk_pct) * max(0.0, balance)
                        / float(stop_pct))
        else:
            order = float(risk_pct) * max(0.0, balance) / float(stop_pct)
        if order <= 1e-6:
            continue
        net, worst_net, drag = trade_net(t, order, depth)
        pnl = order * net / 100.0
        wmark = balance + order * min(0.0, worst_net / 100.0)
        new_bal = balance + pnl
        worst_bal = min(worst_bal, wmark, new_bal)
        peak_equity = max(peak_equity, balance)
        max_dd = max(max_dd, peak_equity - min(wmark, new_bal))
        rec = {
            "entry_day": t["entry_day"],
            "entry_date": _date(t["entry_day"]),
            "entry_minute": int(t["entry_minute"]),
            "entry_hour_utc": t["entry_hour_utc"],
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
        # Floor touch on the open mark (race contest rule).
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
    days = (pass_minute / 1440.0) if passed else (
        (floor_touch["entry_minute"] / 1440.0) if floor_touch and
        floor_touch.get("at") == "open_mark" else
        (floor_touch["exit_minute"] / 1440.0) if floor_touch else None)
    per_day_entries = {}
    for rec in trades:
        d = rec["entry_day"]
        per_day_entries[d] = per_day_entries.get(d, 0) + 1
    return {
        "pass": bool(passed),
        "result": ("PASS" if passed else
                   ("FAIL_floor" if floor_touch else "FAIL_no_target")),
        "days": round(days, 4) if days is not None else None,
        "days_from_first_trade": (round((pass_minute -
                                         trades[0]["entry_minute"]) / 1440.0, 4)
                                  if passed and trades else None),
        "final_balance": round(balance, 4),
        "worst_balance": round(worst_bal, 4),
        "worst_drawdown_usd": round(max_dd, 4),
        "most_trades_one_day": max(per_day_entries.values()) if per_day_entries else 0,
        "most_trades_one_day_detail": (
            [{"day": int(d), "date": _date(d), "trades": int(n)}
             for d, n in sorted(per_day_entries.items(),
                                key=lambda kv: (-kv[1], kv[0]))[:3]]
            if per_day_entries else []),
        "trades_executed": len(trades),
        "floor_touch": floor_touch,
        "events": events,
        "trades": trades,
        "_seq_trades": trades,
    }


def trade_shape(trades, label="path"):
    pnls = [r["pnl_usd"] for r in trades if "floor_touch" not in r or
            r.get("floor_touch") != "open_mark"]
    nets = [r["net_pct"] for r in trades if "floor_touch" not in r or
            r.get("floor_touch") != "open_mark"]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    win_nets = [x for x, p in zip(nets, pnls) if p > 0]
    loss_nets = [x for x, p in zip(nets, pnls) if p <= 0]
    run = 0
    max_run = 0
    for p in pnls:
        if p <= 0:
            run += 1
            max_run = max(max_run, run)
        else:
            run = 0
    # realised and marked equity curve drawdown
    peak = None
    max_dd_real = 0.0
    max_dd_mark = 0.0
    for r in trades:
        b0 = r["balance_before"]
        if peak is None or b0 > peak:
            peak = b0
        wm = r["worst_mark_usd"]
        max_dd_mark = max(max_dd_mark, peak - wm)
        max_dd_real = max(max_dd_real, peak - r["balance_after"])
        peak = max(peak, r["balance_after"])
    return {
        "label": label,
        "trades": len(pnls),
        "wins": len(wins),
        "losses": len(losses),
        "avg_win_usd": round(float(np.mean(wins)), 4) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean(losses)), 4) if losses else 0.0,
        "biggest_win_usd": round(float(max(wins)), 4) if wins else 0.0,
        "biggest_loss_usd": round(float(min(losses)), 4) if losses else 0.0,
        "avg_win_pct": round(float(np.mean(win_nets)), 4) if win_nets else 0.0,
        "avg_loss_pct": round(float(np.mean(loss_nets)), 4) if loss_nets else 0.0,
        "biggest_win_pct": round(float(max(win_nets)), 4) if win_nets else 0.0,
        "biggest_loss_pct": round(float(min(loss_nets)), 4) if loss_nets else 0.0,
        "longest_losing_run": int(max_run),
        "worst_drawdown_usd": round(max_dd_mark, 4),
        "worst_drawdown_realised_usd": round(max_dd_real, 4),
        "worst_drawdown_pct_of_peak": (
            round(100.0 * max_dd_mark / 1000.0, 4)),
    }


def day_spread(trades, start_balance=1000.0):
    by_day = {}
    entry_days = set()
    for r in trades:
        if "floor_touch" in r and r.get("floor_touch") == "open_mark":
            entry_days.add(r["entry_day"])
            continue
        entry_days.add(r["entry_day"])
        d = r["exit_day"]
        by_day[d] = by_day.get(d, 0.0) + float(r["pnl_usd"])
    rows = sorted(by_day.items(), key=lambda kv: (-kv[1], kv[0]))
    total = sum(by_day.values())
    top3 = [{"day": int(d), "date": _date(d),
             "net_usd": round(v, 4),
             "share_of_total_pct": round(100.0 * v / total, 2) if total else 0.0}
            for d, v in rows[:3]]
    top3_sum = sum(v for _, v in rows[:3])
    return {
        "days_with_trade_entry": len(entry_days),
        "entry_days": [_date(d) for d in sorted(entry_days)],
        "days_with_closed_pnl": len(by_day),
        "total_pnl_usd": round(total, 4),
        "top3_days": top3,
        "top3_sum_usd": round(top3_sum, 4),
        "top3_share_of_total_pct": (round(100.0 * top3_sum / total, 2)
                                    if total else 0.0),
        "best_day_share_pct": top3[0]["share_of_total_pct"] if top3 else 0.0,
        "daily_net_usd": [{"day": int(d), "date": _date(d),
                           "net_usd": round(v, 4)}
                          for d, v in sorted(by_day.items())],
    }


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items() if not k.startswith("_")}
    if isinstance(o, list):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — contest walk, trade shape, risk size, day spread")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Batch: `rambo` (Rambo); paper only. No book started, no live file changed.")
    L.append("- Tape: `race_bars_back.npz`, 224 days (2026-01-01..2026-08-12). Cost 0.08% round trip, charged once on exit. Same setup: AVAXUSD dip W15 X2.5% P0.25 G5% H60.")
    L.append("- Contest rule: one position at a time, signals in time order; notional = min(tier slot, risk% x balance / 2.5%); target +12% of tier start, floor -3%; floor checked on worst open mark and on realised close; a pass is target before any floor touch. 25k/100k keep the depth fill from the tier check (order qty vs bar AVAXUSD_V; excess at entry high / exit low).")
    L.append("")
    L.append("## Contest walk per size (5% risk)")
    L.append("")
    L.append("| Size | Start $ | Order rule | Pass | Days | Worst balance $ | Most trades in one day | Final balance $ |")
    L.append("|---|---:|---|---|---:|---:|---:|---:|")
    for name in ("1k", "10k", "25k", "100k"):
        r = doc["contest"][name]
        order_desc = ("$5,000 slot, depth fill" if r["depth"] else
                      ("$5,000 slot, plain fill" if name == "10k" else
                       "$1,000 slot, plain fill"))
        days_txt = "-" if r["days"] is None else f"{r['days']:.2f}"
        L.append(f"| {name} | {r['start']:,.0f} | {order_desc} | "
                 f"{'PASS' if r['pass'] else 'FAIL'} | {days_txt} | "
                 f"{r['worst_balance']:,.2f} | {r['most_trades_one_day']} | "
                 f"{r['final_balance']:,.2f} |")
    L.append("")
    r1 = doc["contest"]["1k"]
    L.append(f"- 1k result: {'PASS' if r1['pass'] else 'FAIL'}. "
             f"Days to pass: {r1['days']}. Worst balance on the way: "
             f"${r1['worst_balance']:,.2f}. Most trades in one day: "
             f"{r1['most_trades_one_day']}.")
    for name in ("25k", "100k"):
        r = doc["contest"][name]
        if not r["pass"]:
            L.append(f"- {name}: FAIL ({r['result']}). Final balance "
                     f"${r['final_balance']:,.2f}; target ${r['target']:,.0f}; "
                     f"worst balance ${r['worst_balance']:,.2f}.")
    shuf = doc.get("shuffle_contest") or {}
    if shuf:
        L.append("")
        L.append("## Shuffle check (20 day-block shuffles, same rule and seeds)")
        L.append("")
        L.append("| Size | Real pass | Real days | Shuffles pass / 20 | Shuffle best days | Shuffle median days | Shuffle worst balance $ |")
        L.append("|---|---|---:|---:|---:|---:|---:|")
        for name in ("1k", "10k", "25k", "100k"):
            sr = shuf["tiers"][name]
            rd = "-" if sr["real_days"] is None else f"{sr['real_days']:.2f}"
            bd = "-" if sr["best_days"] is None else f"{sr['best_days']:.2f}"
            md = "-" if sr["median_days"] is None else f"{sr['median_days']:.2f}"
            L.append(f"| {name} | {'PASS' if sr['real_pass'] else 'FAIL'} | {rd} | "
                     f"{sr['pass_n']}/20 | {bd} | {md} | "
                     f"{sr['worst_balance']:,.2f} |")
    L.append("")
    L.append("## Trade shape at $1k, 5% risk (path until pass)")
    sh = doc["trade_shape_1k"]
    L.append("")
    L.append(f"- Trades: {sh['trades']} ({sh['wins']} wins, {sh['losses']} losses)")
    L.append(f"- Average win: ${sh['avg_win_usd']:.2f} ({sh['avg_win_pct']:.2f}%)")
    L.append(f"- Average loss: -${abs(sh['avg_loss_usd']):.2f} ({sh['avg_loss_pct']:.2f}%)")
    L.append(f"- Biggest win: ${sh['biggest_win_usd']:.2f} ({sh['biggest_win_pct']:.2f}%)")
    L.append(f"- Biggest loss: -${abs(sh['biggest_loss_usd']):.2f} ({sh['biggest_loss_pct']:.2f}%)")
    L.append(f"- Longest losing run: {sh['longest_losing_run']} trade(s)")
    L.append(f"- Worst drawdown from peak (marked): ${sh['worst_drawdown_usd']:.2f}; realised: ${sh['worst_drawdown_realised_usd']:.2f}")
    shf = doc.get("trade_shape_1k_full_tape")
    if shf:
        L.append(f"- Full-tape comparison (all {shf['trades']} non-overlapping setups at $1k): avg win ${shf['avg_win_usd']:.2f}, avg loss ${shf['avg_loss_usd']:.2f}, biggest win ${shf['biggest_win_usd']:.2f}, biggest loss ${shf['biggest_loss_usd']:.2f}, longest losing run {shf['longest_losing_run']}, worst marked drawdown ${shf['worst_drawdown_usd']:.2f}.")
    L.append("")
    L.append("## Risk size at $1k")
    L.append("")
    L.append("Primary = contest slot rule (notional capped at the $1,000 slot). Sensitivity = no slot cap (notional = risk% x balance / 2.5%).")
    L.append("")
    L.append("| Risk % | Rule | Pass | Days | Worst balance $ | Final balance $ | Trades |")
    L.append("|---:|---|---|---:|---:|---:|---:|")
    for row in doc["risk_sizes"]:
        days_txt = "-" if row["days"] is None else f"{row['days']:.2f}"
        L.append(f"| {100 * row['risk_pct']:.0f}% | {row['rule']} | "
                 f"{'PASS' if row['pass'] else 'FAIL'} | {days_txt} | "
                 f"{row['worst_balance']:,.2f} | {row['final_balance']:,.2f} | "
                 f"{row['trades_executed']} |")
    L.append("")
    L.append("- " + doc["risk_summary"])
    L.append("")
    L.append("## Day spread at $1k, 5% risk")
    ds = doc["day_spread_1k"]
    L.append("")
    L.append(f"- Days with a trade (entry day): {ds['days_with_trade_entry']} ({', '.join(ds['entry_days'])})")
    L.append(f"- Days with closed PnL: {ds['days_with_closed_pnl']}")
    L.append(f"- Total PnL: ${ds['total_pnl_usd']:.2f}")
    L.append("")
    L.append("| Rank | Date | Day | Daily net $ | Share of total % |")
    L.append("|---:|---|---:|---:|---:|")
    for i, row in enumerate(ds["top3_days"], 1):
        L.append(f"| {i} | {row['date']} | {row['day']} | "
                 f"{row['net_usd']:.2f} | {row['share_of_total_pct']:.1f} |")
    L.append("")
    L.append(f"- Top 3 days together: ${ds['top3_sum_usd']:.2f} "
             f"({ds['top3_share_of_total_pct']:.1f}% of total). Best day: "
             f"{ds['best_day_share_pct']:.1f}% of total.")
    L.append("- " + doc["day_summary"])
    L.append("")
    return "\n".join(L)


def main():
    t0 = time.time()
    arr, raw, seq = load_seq()
    doc = {
        "format": "scout_sequence_avaxdip_contest_result_v1",
        "kind": "sequence_avaxdip_contest_walk_trade_shape_risk_days",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "tape": {
            "file": "race_bars_back.npz",
            "start": "2026-01-01",
            "end": "2026-08-12",
            "days": N_DAYS,
            "cost_rt": S.COST_RT,
        },
        "setup": {
            "coin": "AVAXUSD",
            "pattern": "dip",
            "window_min": S.W_MIN,
            "entry_move_pct": S.X_PCT,
            "pullback_frac": S.P_FRAC,
            "pullback_pct": S.X_PCT * S.P_FRAC,
            "stop_pct": S.X_PCT,
            "goal_pct": S.G_PCT,
            "hold_min": S.H_MIN,
            "signals_raw": len(raw),
            "signals_non_overlapping": len(seq),
            "overlapping_skipped": len(raw) - len(seq),
            "entry": "next 1m open; one position at a time",
        },
        "contest_rule": {
            "sizing": "notional = min(tier_slot, risk_pct * balance / stop_pct)",
            "risk_pct": 0.05,
            "stop_pct": STOP_PCT,
            "target": "tier_start * 1.12",
            "floor": "tier_start * 0.97",
            "floor_check": "open worst mark and realised close",
            "worst_mark_window": "low from bar after entry through exit bar",
            "depth_fill": "25k and 100k: qty=order/entry_open; part up to AVAXUSD_V fills at normal price; excess at entry bar high / exit bar low",
            "depth_data": "race_bars_back.npz AVAXUSD_V and AVAXUSD_C (Kraken prints); sandbox race_depth.json Sep-Dec outside window",
        },
        "contest": {},
        "risk_sizes": [],
    }
    for name in ("1k", "10k", "25k", "100k"):
        cfg = TIERS[name]
        w = walk(seq, start=cfg["start"], target=cfg["target"],
                 floor=cfg["floor"], slot=cfg["slot"], risk_pct=0.05,
                 stop_pct=STOP_PCT, depth=cfg["depth"], cap_slot=True)
        row = {k: v for k, v in w.items() if k not in ("trades", "_seq_trades")}
        row.update({
            "tier": name,
            "start": cfg["start"],
            "target": cfg["target"],
            "floor": cfg["floor"],
            "slot_usd": cfg["slot"],
            "depth": cfg["depth"],
            "risk_pct": 0.05,
        })
        doc["contest"][name] = row
        if name == "1k":
            doc["trade_shape_1k"] = trade_shape(w["trades"], "1k_path")
            doc["day_spread_1k"] = day_spread(w["trades"])
            doc["contest"]["1k"]["_walk"] = w

    # Risk sizes at 1k: primary capped slot rule, plus uncapped sensitivity.
    risk_rows = []
    for rp in (0.02, 0.05, 0.10):
        w = walk(seq, start=1000.0, target=1120.0, floor=970.0, slot=1000.0,
                 risk_pct=rp, stop_pct=STOP_PCT, depth=False, cap_slot=True)
        row = {k: v for k, v in w.items() if k not in ("trades", "_seq_trades")}
        row.update({"risk_pct": rp, "rule": "slot_cap"})
        doc["risk_sizes"].append(row)
        for r2 in [row]:
            pass
        if rp == 0.05:
            risk_trades_5 = w["trades"]
        if rp == 0.10:
            risk_trades_10 = w["trades"]
    # Uncapped sensitivity for 5% and 10%.
    uncapped = {}
    for rp in (0.05, 0.10):
        w = walk(seq, start=1000.0, target=1120.0, floor=970.0, slot=1000.0,
                 risk_pct=rp, stop_pct=STOP_PCT, depth=False, cap_slot=False)
        row = {k: v for k, v in w.items() if k not in ("trades", "_seq_trades")}
        row.update({"risk_pct": rp, "rule": "no_slot_cap"})
        doc["risk_sizes"].append(row)
        uncapped[rp] = row
    # Full-tape shape at 1k for comparison.
    w_full = walk(seq, start=1000.0, target=1e18, floor=-1e18, slot=1000.0,
                  risk_pct=0.05, stop_pct=STOP_PCT, depth=False,
                  cap_slot=True)
    doc["trade_shape_1k_full_tape"] = trade_shape(w_full["trades"],
                                                   "1k_full_tape")

    # Risk summary sentence.
    capped = {r["risk_pct"]: r for r in doc["risk_sizes"]
              if r["rule"] == "slot_cap"}
    pass_capped = [r for r in capped.values() if r["pass"]]
    fastest = min(pass_capped, key=lambda r: r["days"]) if pass_capped else None
    floor_rows = [r for r in capped.values() if r["result"] == "FAIL_floor"]
    msg = ""
    if fastest:
        ties = [r["risk_pct"] for r in pass_capped
                if abs(r["days"] - fastest["days"]) < 1e-6]
        msg += ("Slot-cap rule: fastest to $1,120 is "
                + "/".join(f"{100 * x:.0f}%" for x in ties)
                + f" in {fastest['days']:.2f} days. ")
    if floor_rows:
        msg += ("Breaks $970 floor: "
                + ", ".join(f"{100 * r['risk_pct']:.0f}%" for r in floor_rows)
                + ". ")
    else:
        msg += ("No risk size breaks the $970 floor under the slot-cap rule. ")
    u50 = uncapped.get(0.05)
    u100 = uncapped.get(0.10)
    if u100 and u100["result"] == "FAIL_floor":
        msg += (f"Without the slot cap, 10% breaks $970 on trade "
                f"{u100['trades_executed']} (worst ${u100['worst_balance']:,.2f}); "
                f"5% then passes in {u50['days']:.2f} days and 2% in "
                f"{capped[0.02]['days']:.2f} days. ")
    doc["risk_summary"] = msg.strip()

    ds = doc["day_spread_1k"]
    top = ds["top3_days"]
    if ds["total_pnl_usd"] > 0:
        if len(top) == 3 and top[0]["net_usd"] > 0:
            # Concentration wording: top day share and top3 share.
            if ds["best_day_share_pct"] >= 50.0:
                slip = "one day does most of the work"
            elif ds["top3_share_of_total_pct"] >= 75.0:
                slip = "top 3 days do most of the work; gains are concentrated"
            else:
                slip = "gains are spread over more than 3 days"
            doc["day_summary"] = (
                f"Top 3 days = {ds['top3_share_of_total_pct']:.1f}% of total; "
                f"best day = {ds['best_day_share_pct']:.1f}% of total; "
                f"{slip}.")
        else:
            doc["day_summary"] = "Not enough positive days to rank."
    else:
        doc["day_summary"] = "No positive PnL."

    # 20-shuffle contest check: same day-block permutations and seeds as
    # the prior AVAX checks.  The walked setup stays fixed.
    shuf_rows = {name: [] for name in TIERS}
    for rep in range(S.N_SHUFFLES):
        rng = S._rng(rep)
        sh = S._shuffle_with_volume(arr, rng)
        _raw_sh, seq_sh = build_seq(sh)
        for name, cfg in TIERS.items():
            wsh = walk(seq_sh, start=cfg["start"], target=cfg["target"],
                       floor=cfg["floor"], slot=cfg["slot"], risk_pct=0.05,
                       stop_pct=STOP_PCT, depth=cfg["depth"], cap_slot=True)
            shuf_rows[name].append({
                "rep": rep, "pass": wsh["pass"], "days": wsh["days"],
                "result": wsh["result"], "worst_balance": wsh["worst_balance"],
                "final_balance": wsh["final_balance"],
            })
    shuf_out = {"runs": S.N_SHUFFLES, "seed_base": S.SHUFFLE_BASE_SEED,
                "tiers": {}}
    for name in TIERS:
        rows = shuf_rows[name]
        pass_rows = [r for r in rows if r["pass"]]
        days = [r["days"] for r in pass_rows if r["days"] is not None]
        shuf_out["tiers"][name] = {
            "real_pass": doc["contest"][name]["pass"],
            "real_days": doc["contest"][name]["days"],
            "pass_n": len(pass_rows),
            "pass_rate": round(len(pass_rows) / len(rows), 4) if rows else 0.0,
            "best_days": round(min(days), 4) if days else None,
            "median_days": round(float(np.median(days)), 4) if days else None,
            "worst_balance": round(min(r["worst_balance"] for r in rows), 2) if rows else None,
            "floor_hits": sum(1 for r in rows if r["result"] == "FAIL_floor"),
            "no_target": sum(1 for r in rows if r["result"] == "FAIL_no_target"),
            "runs": rows,
        }
    doc["shuffle_contest"] = shuf_out

    # Remove private walk objects before writing.
    for name in doc["contest"]:
        doc["contest"][name].pop("_walk", None)

    out = clean(doc)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    report = build_report(out)
    OUT_MD.write_text(report, encoding="utf-8")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD} elapsed={time.time()-t0:.2f}s")
    print(report)


if __name__ == "__main__":
    main()
