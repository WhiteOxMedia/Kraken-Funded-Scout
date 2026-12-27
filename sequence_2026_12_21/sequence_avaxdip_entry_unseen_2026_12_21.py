"""AVAXUSD dip: entry choice on the 39 unseen days vs the tuned tape (Rocky).

Paper only.  No live file, config or book changed.

Tape: race_bars_back.npz, AVAXUSD, 1m bars.
  Tuned tape: days 0..223 (2026-01-01..2026-08-12), 224 days.
  Unseen 39 days: days 224..262 (2026-08-13..2026-09-20, ending at
  2026-09-21 00:00 UTC), loaded as its own slice, same as Rambo's
  SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md section 4.
  Holdout days 92-122 are never read.

Rule: 15-minute drop of 2.5%, turn up 0.625% from the low, goal +5%,
stop -2%, hold 60 minutes, one position, stop wins same-bar ties,
0.08% round trip cost, $1,000 order.

Three entries:
  1. market_no_delay: buy at the next 1m open after the turn-up close.
  2. market_0p05_worse_fill: same, buy price x 1.0005 (0.05% worse).
  3. limit_0p22_below_12m: buy limit at trigger_close x (1 - 0.0022),
     fill if the low of any of the next 12 bars is <= limit; fill at the
     limit price; no fill = miss; exits from the fill bar.

Start-day judge: fresh $1,000 every 5th day, $1,000 order, target
$1,120, floor $970, pass = target before floor touch.  On the tuned
tape 45 starts (days 0..220).  On the 39-day unseen slice it allows
8 starts (days 0,5,...,35).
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
import sequence_avaxdip_limit_2026_12_21 as LM

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_entry_unseen_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_ENTRY_UNSEEN_ROCKY_REPORT.md"

TUNED_DAYS = 224
UNSEEN_START_DAY = 224
UNSEEN_DAYS = 39
TAPE_START_TUNED = datetime(2026, 1, 1, tzinfo=timezone.utc)
TAPE_START_UNSEEN = datetime(2026, 8, 13, tzinfo=timezone.utc)
COST_RT = 0.0008
ORDER_USD = 1000.0
LIMIT_K = 0.0022
LIMIT_N = 12
SLIP_005 = 0.0005
ENTRIES = ("market_no_delay", "market_0p05_worse_fill", "limit_0p22_below_12m")


def _date(start_dt, day):
    return (start_dt + timedelta(days=int(day))).strftime("%Y-%m-%d")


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
            "start_day": int(s),
            "pass": bool(w["pass"]),
            "result": w["result"],
            "days": days,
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
        "starts": len(rows),
        "step_days": 5,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4),
        "median_days": round(float(np.median(pd)), 4) if pd else None,
        "best_days": round(float(min(pd)), 4) if pd else None,
        "worst_days": round(float(max(pd)), 4) if pd else None,
        "floor_touches": floor_n,
        "no_target": no_target,
        "no_trades": no_trades,
        "mean_worst_balance": round(float(np.mean(
            [r["worst_balance"] for r in rows])), 2),
        "min_worst_balance": round(float(min(
            r["worst_balance"] for r in rows)), 2),
        "per_start": rows,
    }


def trade_rows(seq, start_dt, fills_map=None):
    """Contract walk stats plus compact trade list for a sequence."""
    if not seq:
        return {"trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0,
                "total_net_usd": 0.0, "mean_net_pct": 0.0,
                "final_balance": 1000.0, "worst_balance": 1000.0,
                "outcomes": {}, "trades_list": []}
    fw = H.full_walk(seq)
    rows = fw["rows"]
    pnls = [r["pnl_usd"] for r in rows]
    nets = [r["net_pct"] for r in rows]
    wins = sum(1 for p in pnls if p > 0)
    tl = []
    for i, r in enumerate(rows):
        src = seq[i]
        entry_day = int(src["entry_day"])
        exit_day = int(src["exit_day"])
        tl.append({
            "trade_no": i + 1,
            "signal_entry_bar": int(src.get("signal_entry_t", src.get("entry_t", 0))),
            "entry_bar": int(src.get("fill_bar", src.get("entry_bar", src["entry_t"]))),
            "entry_date": _date(start_dt, entry_day),
            "entry_day": entry_day,
            "entry_minute": int(src["entry_minute"]),
            "entry_px": round(float(src["entry_px"]), 6),
            "entry_fill_px": round(float(src.get("entry_fill_px", src["entry_px"])), 6),
            "exit_date": _date(start_dt, exit_day),
            "exit_day": exit_day,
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
        "wins": wins,
        "losses": len(rows) - wins,
        "win_rate": round(wins / len(rows), 4),
        "total_net_usd": round(sum(pnls), 2),
        "mean_net_pct": round(float(np.mean(nets)), 4),
        "mean_net_usd": round(float(np.mean(pnls)), 2),
        "avg_win_usd": round(float(np.mean([p for p in pnls if p > 0])), 2) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean([p for p in pnls if p <= 0])), 2) if wins < len(rows) else 0.0,
        "final_balance": fw["final_balance"],
        "worst_balance": fw["worst_balance"],
        "outcomes": dict(collections.Counter(t["outcome"] for t in seq)),
        "trades_list": tl,
    }


def contest_walk_summary(seq):
    cw = H.contest_walk0(seq, keep_trades=False)
    return {k: cw[k] for k in (
        "pass", "result", "days", "final_balance", "worst_balance",
        "worst_drawdown_usd", "trades_executed", "floor_touch", "events")}


def run_market(arr, ent_t, slip, start_dt, start_days):
    raw = H.build_raw(arr, ent_t, 0.0, slip)
    seq = H.select_seq(raw, 0)
    st = trade_rows(seq, start_dt)
    j = judge_starts(raw, start_days)
    out = {
        "raw_signals": len(raw),
        "fills": st["trades"],
        "misses": 0,
        "skipped_while_in_position": len(raw) - st["trades"],
        "full_tape": st,
        "start_day_judge": j,
        "contest_walk_from_1000": contest_walk_summary(seq),
        "missed_signals": None,
    }
    return out


def run_limit(arr, ent_t, k, N, start_dt, start_days):
    all_rows = LM.limit_rows(arr, ent_t, k, N)
    fills, misses, skipped = LM.select_day0(all_rows, ent_t)
    st = trade_rows(fills, start_dt)
    raw_fills = [r for r in all_rows if r["fill_bar"] is not None]
    raw_fills.sort(key=lambda z: (z["entry_minute"], z["signal_entry_t"]))
    j = judge_starts(raw_fills, start_days)
    miss_trades = []
    for idx in misses:
        te = int(ent_t[idx])
        mt = LM.market_trade(arr, te)
        if mt is None:
            continue
        miss_trades.append({
            "signal_idx": idx,
            "signal_entry_bar": te,
            "entry_date": _date(start_dt, te // 1440),
            "entry_px": round(mt["entry_px"], 6),
            "exit_px": round(mt["exit_base_px"], 6),
            "outcome": mt["outcome"],
            "net_pct": round(mt["net_pct_base"], 4),
            "pnl_usd": round(ORDER_USD * mt["net_pct_base"] / 100.0, 2),
        })
    miss_net = round(sum(x["pnl_usd"] for x in miss_trades), 2)
    miss_wins = sum(1 for x in miss_trades if x["pnl_usd"] > 0)
    return {
        "raw_signals": len(all_rows),
        "fills": len(fills),
        "misses": len(misses),
        "skipped_while_in_position": len(skipped),
        "raw_fills": len(raw_fills),
        "fill_rate": (round(len(fills) / (len(fills) + len(misses)), 4)
                      if (len(fills) + len(misses)) else 0.0),
        "full_tape": st,
        "start_day_judge": j,
        "contest_walk_from_1000": contest_walk_summary(fills),
        "missed_signals": {
            "count": len(miss_trades),
            "market_would_win": miss_wins,
            "market_would_lose": len(miss_trades) - miss_wins,
            "market_net_usd": miss_net,
            "market_mean_usd": round(miss_net / len(miss_trades), 2) if miss_trades else 0.0,
            "trades": miss_trades,
        },
    }


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — entry choice on the 39 unseen days (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.")
    L.append("- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, goal +5%, stop -2%, hold 60 minutes, one position, stop first on ties, 0.08% round trip cost, $1,000 order. Holdout days 92-122 are never read.")
    L.append("- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC; 39 days), loaded as its own slice like Rambo's forecast report section 4.")
    L.append("- Entries: market at the next open; market with a 0.05% worse buy fill (price x 1.0005, exits per rule); buy limit 0.22% below the turn-up close with a 12-minute wait (fill at limit price if any of the next 12 bars trades down to it; no fill = miss; exits from the fill bar).")
    L.append("- Start-day judge: fresh $1,000 every 5th day, $1,000 order, target $1,120, floor $970, pass = target before floor touch. Tuned: 45 starts. Unseen: 8 starts (days 0,5,...,35), all the 39-day slice allows.")
    L.append("")

    rows = doc["table"]
    L.append("## 1. Six-row result table")
    L.append("")
    L.append("| Entry | Tape | Trades | Fills | Misses | Win % | Net $ | Worst balance $ |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        L.append(f"| {r['entry_label']} | {r['tape_label']} | {r['trades']} | {r['fills']} | "
                 f"{r['misses']} | {100 * r['win_rate']:.1f} | {fmt_money(r['total_net_usd'])} | "
                 f"{fmt_money(r['worst_balance'])} |")
    L.append("")
    L.append("- Net $ is on filled trades only at a $1,000 order; win rate = trades with net > 0 after cost. Worst balance is the lowest marked balance from the $1,000 walk (realised close and worst open mark). For market rows fills = trades and misses = 0.")
    L.append(f"- Cross-check: on tuned days the no-delay row matches the forecast sheet (33 trades, +$268.00, worst $991.28). On unseen days it matches Rambo's forecast report section 4 (8 trades, final $1,038.00, worst $992.76).")
    L.append(f"- Signals skipped while a filled trade was open: tuned market {doc['entries']['market_no_delay']['tuned']['skipped_while_in_position']}, tuned limit {doc['entries']['limit_0p22_below_12m']['tuned']['skipped_while_in_position']}; unseen market {doc['entries']['market_no_delay']['unseen']['skipped_while_in_position']}, unseen limit {doc['entries']['limit_0p22_below_12m']['unseen']['skipped_while_in_position']}.")
    L.append("")

    L.append("## 2. What happened on the unseen days")
    L.append("")
    mu = doc["entries"]["market_no_delay"]["unseen"]
    wu = doc["entries"]["market_0p05_worse_fill"]["unseen"]
    lu = doc["entries"]["limit_0p22_below_12m"]["unseen"]
    mt = doc["entries"]["market_no_delay"]["tuned"]
    wt = doc["entries"]["market_0p05_worse_fill"]["tuned"]
    lt = doc["entries"]["limit_0p22_below_12m"]["tuned"]
    L.append(f"- Market at the next open on unseen days: {mu['full_tape']['trades']} trades, {100 * mu['full_tape']['win_rate']:.1f}% wins, net ${mu['full_tape']['total_net_usd']:.2f}, worst balance ${mu['full_tape']['worst_balance']:.2f}.")
    L.append(f"- Market with a 0.05% worse fill on unseen days: {wu['full_tape']['trades']} trades, {100 * wu['full_tape']['win_rate']:.1f}% wins, net ${wu['full_tape']['total_net_usd']:.2f}, worst balance ${wu['full_tape']['worst_balance']:.2f}.")
    L.append(f"- Limit 0.22% / 12m on unseen days: {lu['fills']} fills, {lu['misses']} misses, {lu['skipped_while_in_position']} skipped while in position, {100 * lu['full_tape']['win_rate']:.1f}% wins, net ${lu['full_tape']['total_net_usd']:.2f}, worst balance ${lu['full_tape']['worst_balance']:.2f}.")
    L.append(f"- The limit's tuned gain did not repeat: on tuned days the limit beat the 0.05% worse market fill by ${abs(lt['full_tape']['total_net_usd'] - wt['full_tape']['total_net_usd']):.2f} (${lt['full_tape']['total_net_usd']:.2f} vs ${wt['full_tape']['total_net_usd']:.2f}); on unseen days it came in ${abs(lu['full_tape']['total_net_usd'] - wu['full_tape']['total_net_usd']):.2f} behind that market fill (${lu['full_tape']['total_net_usd']:.2f} vs ${wu['full_tape']['total_net_usd']:.2f}), and ${abs(lu['full_tape']['total_net_usd'] - mu['full_tape']['total_net_usd']):.2f} behind no-delay market (${mu['full_tape']['total_net_usd']:.2f}).")
    lms = lu["missed_signals"]
    L.append(f"- The limit's unseen misses: {lms['count']} signals. Bought at the next open instead, they would have made ${lms['market_net_usd']:.2f} ({lms['market_would_win']} winners, {lms['market_would_lose']} losers). Its {lu['fills']} filled trades made ${lu['full_tape']['total_net_usd']:.2f}.")
    L.append("")

    L.append("| Unseen limit trade | Entry date | Outcome | Net % | PnL $ | Balance after $ |")
    L.append("|---|---|---|---:|---:|---:|")
    for t in lu["full_tape"]["trades_list"]:
        L.append(f"| {t['trade_no']} | {t['entry_date']} | {t['outcome']} | {t['net_pct']:.2f} | "
                 f"{t['pnl_usd']:.2f} | {t['balance_after']:.2f} |")
    L.append("")
    L.append("| Unseen limit missed signal | Entry date | Market outcome | PnL $ |")
    L.append("|---|---|---|---:|")
    for t in lms["trades"]:
        L.append(f"| signal {t['signal_idx']} | {t['entry_date']} | {t['outcome']} | {t['pnl_usd']:.2f} |")
    L.append("")

    L.append("## 3. Start-day judge")
    L.append("")
    L.append("| Entry | Tuned 45-start pass | Tuned median days | Tuned floor touches | Tuned worst bal $ | Unseen 8-start pass | Unseen floor touches | Unseen worst bal $ |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for key, label in (("market_no_delay", "Market at next open"),
                       ("market_0p05_worse_fill", "Market, 0.05% worse fill"),
                       ("limit_0p22_below_12m", "Limit 0.22% / 12m")):
        e = doc["entries"][key]
        jt = e["tuned"]["start_day_judge"]; ju = e["unseen"]["start_day_judge"]
        medt = "-" if jt["median_days"] is None else f"{jt['median_days']:.2f}"
        L.append(f"| {label} | {jt['pass_n']}/{jt['starts']} | {medt} | {jt['floor_touches']} | "
                 f"{fmt_money(jt['min_worst_balance'])} | {ju['pass_n']}/{ju['starts']} | "
                 f"{ju['floor_touches']} | {fmt_money(ju['min_worst_balance'])} |")
    L.append("")
    L.append("- The unseen slice is only 39 days, shorter than the 70-93 day median pass time on tuned days. No unseen start can pass the +$1,120 target, so the unseen 8-start judge shows 0/8 for all three entries; no unseen start hits the $970 floor. Use it as a check on drawdown, not on pass speed.")
    L.append("")

    L.append("## 4. Entry decision for the live forward book")
    L.append("")
    L.append(doc["decision"])
    L.append("")
    L.append("## Limits")
    L.append("")
    L.append("- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.")
    L.append("- Unseen slice is 39 days (12 raw signals, 8-12 trades). That is a small sample; one trade moves the net by a lot. The slice is loaded on its own, so the first 15 minutes and the last 60 minutes are clipped like Rambo's forecast unseen rerun.")
    L.append("- Fill = limit price even when the bar opens below it (conservative). 1m OHLC bars cannot show the order inside a minute.")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_entry_unseen_rocky.json`, `sequence_avaxdip_entry_unseen_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    # Tuned tape.
    arr_t, _ = S.load_avax()
    ent_t, _ = S.gen_signals(arr_t, 15, 0.025, 0.25, TUNED_DAYS * 1440, 1)
    ent_t = [int(x) for x in ent_t]
    starts_t = list(range(0, TUNED_DAYS, 5))
    print("tuned raw signals", len(ent_t), "starts", len(starts_t), flush=True)

    # Unseen 39 days.
    arr_u = load_slice(UNSEEN_START_DAY, UNSEEN_DAYS)
    ent_u, _ = S.gen_signals(arr_u, 15, 0.025, 0.25, UNSEEN_DAYS * 1440, 1)
    ent_u = [int(x) for x in ent_u]
    starts_u = list(range(0, UNSEEN_DAYS, 5))
    print("unseen raw signals", len(ent_u), "starts", len(starts_u), flush=True)

    entries = {}
    for name in ENTRIES:
        if name == "market_no_delay":
            tuned = run_market(arr_t, ent_t, 0.0, TAPE_START_TUNED, starts_t)
            unseen = run_market(arr_u, ent_u, 0.0, TAPE_START_UNSEEN, starts_u)
        elif name == "market_0p05_worse_fill":
            tuned = run_market(arr_t, ent_t, SLIP_005, TAPE_START_TUNED, starts_t)
            unseen = run_market(arr_u, ent_u, SLIP_005, TAPE_START_UNSEEN, starts_u)
        else:
            tuned = run_limit(arr_t, ent_t, LIMIT_K, LIMIT_N, TAPE_START_TUNED, starts_t)
            unseen = run_limit(arr_u, ent_u, LIMIT_K, LIMIT_N, TAPE_START_UNSEEN, starts_u)
        entries[name] = {"tuned": tuned, "unseen": unseen}
        for tag, x in (("tuned", tuned), ("unseen", unseen)):
            f = x["full_tape"]; j = x["start_day_judge"]
            print(f"{name} {tag}: trades={f['trades']} fills={x['fills']} misses={x['misses']} "
                  f"win={100 * f['win_rate']:.1f}% net=${f['total_net_usd']:.2f} "
                  f"worst=${f['worst_balance']:.2f} judge={j['pass_n']}/{j['starts']} "
                  f"floor={j['floor_touches']}", flush=True)

    # Cross-checks against published numbers.
    mtt = entries["market_no_delay"]["tuned"]["full_tape"]
    mtu = entries["market_no_delay"]["unseen"]["full_tape"]
    assert mtt["trades"] == 33 and abs(mtt["total_net_usd"] - 268.00) < 0.05, mtt
    assert abs(mtt["worst_balance"] - 991.28) < 0.01, mtt["worst_balance"]
    assert mtu["trades"] == 8 and abs(mtu["total_net_usd"] - 38.00) < 0.05, mtu
    assert abs(mtu["worst_balance"] - 992.76) < 0.01, mtu["worst_balance"]
    lt = entries["limit_0p22_below_12m"]["tuned"]
    assert lt["fills"] == 29 and lt["misses"] == 7 and abs(lt["full_tape"]["total_net_usd"] - 259.62) < 0.05, lt
    print("cross-checks vs forecast, unseen rerun and hill grid: OK", flush=True)

    labels = {
        "market_no_delay": "Market at next open",
        "market_0p05_worse_fill": "Market, 0.05% worse fill",
        "limit_0p22_below_12m": "Limit 0.22% below, 12m wait",
    }
    table = []
    for name in ENTRIES:
        for tag, tlabel in (("tuned", "Tuned 224 days"), ("unseen", "Unseen 39 days")):
            x = entries[name][tag]; f = x["full_tape"]
            table.append({
                "entry": name,
                "entry_label": labels[name],
                "tape": tag,
                "tape_label": tlabel,
                "trades": f["trades"],
                "fills": x["fills"],
                "misses": x["misses"],
                "win_rate": f["win_rate"],
                "total_net_usd": f["total_net_usd"],
                "worst_balance": f["worst_balance"],
            })

    mu = entries["market_no_delay"]["unseen"]["full_tape"]
    wu = entries["market_0p05_worse_fill"]["unseen"]["full_tape"]
    lu = entries["limit_0p22_below_12m"]["unseen"]
    luf = lu["full_tape"]
    mt = entries["market_no_delay"]["tuned"]["full_tape"]
    wt = entries["market_0p05_worse_fill"]["tuned"]["full_tape"]
    ltf = entries["limit_0p22_below_12m"]["tuned"]["full_tape"]
    decision = (
        f"**Use market at the push for the live forward book.** The tuned tape could not settle it "
        f"(limit ${ltf['total_net_usd']:.2f} vs market with a 0.05% worse fill ${wt['total_net_usd']:.2f}, "
        f"a gain of ${ltf['total_net_usd'] - wt['total_net_usd']:.2f}), but on the 39 unseen days the "
        f"limit made only **${luf['total_net_usd']:.2f}** ({lu['fills']} fills, {lu['misses']} misses, "
        f"{100 * luf['win_rate']:.1f}% wins) against **${mu['total_net_usd']:.2f}** for market at the next "
        f"open ({mu['trades']} trades, {100 * mu['win_rate']:.1f}% wins) and ${wu['total_net_usd']:.2f} for "
        f"market with a 0.05% worse fill. The number that decided it: the limit came in "
        f"${wu['total_net_usd'] - luf['total_net_usd']:.2f} behind market with a 0.05% worse fill on unseen days "
        f"(${mu['total_net_usd'] - luf['total_net_usd']:.2f} behind no-delay market). The limit's 4 unseen misses "
        f"would have made ${lu['missed_signals']['market_net_usd']:.2f} at the next open. The tuned gain did "
        f"not repeat on unseen days; pick market at the push and keep the fill tight."
    )

    doc = {
        "format": "scout_sequence_avaxdip_entry_unseen_result_v1",
        "kind": "sequence_avaxdip_entry_unseen_check",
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
            "cost_rt": COST_RT,
            "tuned": {"start_day": 0, "end_day": 223, "start": "2026-01-01",
                      "end": "2026-08-12", "days": TUNED_DAYS},
            "unseen": {"start_day": UNSEEN_START_DAY, "end_day": UNSEEN_START_DAY + UNSEEN_DAYS - 1,
                       "start": "2026-08-13", "end": "2026-09-20",
                       "ends_at": "2026-09-21T00:00:00Z", "days": UNSEEN_DAYS,
                       "loaded_as_own_slice": True},
            "holdout_days_92_122_read": False,
        },
        "rule": {
            "coin": "AVAXUSD", "pattern": "dip", "window_min": 15,
            "entry_move_pct": 2.5, "pullback_pct": 0.625,
            "goal_pct": 5.0, "stop_pct": 2.0, "hold_min": 60,
            "positions": 1, "tie_rule": "stop first on same-bar tie",
            "order_usd": ORDER_USD, "cost_rt": COST_RT,
        },
        "entries_definition": {
            "market_no_delay": "buy at next 1m open after turn-up close",
            "market_0p05_worse_fill": "same, buy fill = entry open x 1.0005",
            "limit_0p22_below_12m": "buy limit at trigger_close x (1 - 0.0022), fills if low of any of next 12 bars <= limit, fill at limit price, no fill = miss, exits from fill bar",
        },
        "start_day_judge_rule": "fresh $1,000 every 5th day, $1,000 order, target $1,120, floor $970, pass = target before floor touch; tuned 45 starts (days 0..220), unseen 8 starts (days 0..35)",
        "entries": entries,
        "table": table,
        "decision": decision,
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
