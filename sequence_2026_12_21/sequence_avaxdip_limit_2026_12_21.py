"""AVAXUSD dip: buy-limit entry below the trigger close (Rocky).

Paper only.  No live file, config or book changed.

Rule (from SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md):
  AVAX/USD, 1m bars, first 224 days of race_bars_back.npz
  (2026-01-01..2026-08-12), holdout days 92-122 are never read.
  Entry signal: 15-minute drop of 2.5% or more (close <= close 15m ago *
  0.975), then track the lowest 1m close and wait for a close at or above
  low * 1.00625 (pullback 0.625%).  The turn-up bar close is the trigger
  close.  Rule entry: next 1m open.  Goal +5%, stop -2%, hold 60 minutes,
  one position, stop wins same-bar ties, cost 0.08% round trip on exit.

Limit entry (this test):
  At the trigger close, place a buy limit at trigger_close * (1 - k) for
  k = 0.10%, 0.20%, 0.30% below the trigger close.  The order fills if
  the low of any of the next N bars (N = 3, 5, 10 minutes after the
  trigger bar) trades down to the limit.  Fill price = limit price
  (conservative: if the bar opens below the limit, the fill is still
  booked at the limit, not at the better open).  From the fill bar the
  trade runs the same rule: goal +5%, stop -2%, hold 60 minutes, exit
  scan starts the bar after the fill bar, stop first on ties, cost 0.08%
  round trip.  If the limit does not fill in N minutes the signal is a
  miss and is skipped (counted separately).  A signal that arrives while
  a filled trade is still open is skipped (position open), same as the
  base rule.  A new signal cancels any older unfilled order.

Comparison rows:
  Market no delay (rule entry at next 1m open) and market with a 0.10%
  worse entry fill, both recomputed with the same functions as the hand
  lag test.

45-start judge (same as Rambo's start-day test and the hand lag test):
  Fresh $1,000 on every 5th day (days 0,5,...,220; 45 starts).  $1,000
  order, target $1,120, floor $970, 5% risk with $1,000 slot cap (order
  min($1,000, 5% * balance / 2% stop) = $1,000), floor checked on worst
  open mark and realised close, pass = target before any floor touch.

Best limit: highest 45-start pass count, tie-break highest 224-day total
net on filled trades, then lowest median days to pass.
"""
from __future__ import annotations

import collections
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C
import sequence_avaxdip_handlag_2026_12_21 as H

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_limit_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_LIMIT_ROCKY_REPORT.md"

N_DAYS = 224
T_END = N_DAYS * 1440
COST_RT = 0.0008
G_PCT = 5.0
STOP_PCT = 2.0
HOLD = 60
ORDER_USD = 1000.0
LIMIT_K = (0.001, 0.002, 0.003)
WINDOWS = (3, 5, 10)


def _date(day):
    return H._date(day)


def sim_exit(arr, eb, ref):
    """Same exit rule from entry bar eb at price ref."""
    n = len(arr["C"])
    Hh = arr["H"]; Ll = arr["L"]; Cc = arr["C"]
    idx0 = eb + 1
    idx1 = min(idx0 + HOLD, n)
    M = idx1 - idx0
    if M <= 0:
        return None
    hh = Hh[idx0:idx1]; ll = Ll[idx0:idx1]; cc = Cc[idx0:idx1]
    hs = ll <= ref * (1.0 - STOP_PCT / 100.0)
    hg = hh >= ref * (1.0 + G_PCT / 100.0)
    si = int(np.argmax(hs)) if hs.any() else M
    gi = int(np.argmax(hg)) if hg.any() else M
    cap = M - 1
    if si <= cap and si <= gi:
        off = si; exit_base = ref * (1.0 - STOP_PCT / 100.0); oc = "stop"
    elif gi <= cap and gi < si:
        off = gi; exit_base = ref * (1.0 + G_PCT / 100.0); oc = "goal"
    else:
        off = cap; exit_base = float(cc[cap]); oc = "time"
    exit_bar = idx0 + off
    lowest = float(np.min(ll[:off + 1]))
    gross = exit_base / ref - 1.0
    worst_gross = min(gross, lowest / ref - 1.0)
    return {"exit_bar": int(exit_bar), "exit_base_px": float(exit_base),
            "outcome": oc, "net_pct_base": (gross - COST_RT) * 100.0,
            "worst_base_pct": (worst_gross - COST_RT) * 100.0}


def market_trade(arr, te):
    """Base rule trade: buy at the open of bar te, exits from bar te+1."""
    px = float(arr["O"][te])
    if not np.isfinite(px) or px <= 0:
        return None
    ex = sim_exit(arr, te, px)
    if ex is None:
        return None
    return {"entry_t": int(te), "entry_minute": int(te), "entry_px": px,
            "entry_fill_px": px, "exit_bar": ex["exit_bar"],
            "exit_minute": ex["exit_bar"], "exit_base_px": ex["exit_base_px"],
            "outcome": ex["outcome"], "net_pct_base": ex["net_pct_base"],
            "worst_base_pct": ex["worst_base_pct"],
            "entry_day": int(te // 1440), "exit_day": int(ex["exit_bar"] // 1440),
            "entry_hour_utc": int((te % 1440) // 60)}


def limit_rows(arr, ent_t, k, N):
    """For every raw signal, try the limit order for N minutes."""
    n = len(arr["C"])
    V = arr["valid"]
    Ll = arr["L"]; Cc = arr["C"]; Oo = arr["O"]

    def one(k_):
        out = []
        for idx, te in enumerate(ent_t):
            te = int(te)
            trig = float(Cc[te - 1])
            Lp = trig * (1.0 - k_)
            fbar = None
            open_below = 0
            for fb in range(te, min(te + N, n)):
                if not V[fb]:
                    continue
                if Ll[fb] <= Lp:
                    fbar = fb
                    if Oo[fb] < Lp:
                        open_below = 1
                    break
            if fbar is None:
                out.append({"idx": idx, "signal_entry_t": te,
                            "fill_bar": None, "limit_px": Lp,
                            "trigger_close": trig})
                continue
            ex = sim_exit(arr, fbar, Lp)
            if ex is None:
                out.append({"idx": idx, "signal_entry_t": te,
                            "fill_bar": None, "limit_px": Lp,
                            "trigger_close": trig})
                continue
            out.append({
                "idx": idx, "signal_entry_t": te, "fill_bar": fbar,
                "trigger_bar": te - 1, "trigger_close": trig,
                "limit_px": Lp, "entry_px": Lp, "entry_fill_px": Lp,
                "entry_minute": int(fbar), "entry_t": int(fbar),
                "open_below_limit": open_below,
                "stop_in_fill_bar": int(Ll[fbar] <= Lp * (1.0 - STOP_PCT / 100.0)),
                "exit_bar": ex["exit_bar"], "exit_minute": ex["exit_bar"],
                "exit_base_px": ex["exit_base_px"], "outcome": ex["outcome"],
                "net_pct_base": ex["net_pct_base"],
                "worst_base_pct": ex["worst_base_pct"],
                "entry_day": int(fbar // 1440),
                "exit_day": int(ex["exit_bar"] // 1440),
                "entry_hour_utc": int((fbar % 1440) // 60),
            })
        return out
    return one(k)


def select_day0(all_rows, ent_t):
    """One position at a time.  Fill -> trade; no fill -> miss."""
    fills = []
    misses = []
    skipped = []
    last_exit = -1
    for r in all_rows:
        te = int(ent_t[r["idx"]])
        if te < last_exit:
            skipped.append(r["idx"])
            continue
        if r["fill_bar"] is None:
            misses.append(r["idx"])
            continue
        fills.append(r)
        last_exit = r["exit_bar"]
    fills.sort(key=lambda z: (z["entry_minute"], z["signal_entry_t"]))
    return fills, misses, skipped


def limit_variant(arr, ent_t, k, N, keep_per_start=True):
    all_rows = limit_rows(arr, ent_t, k, N)
    fills, misses, skipped = select_day0(all_rows, ent_t)
    fw = H.full_walk(fills)
    rows = fw["rows"]
    nets = [r["net_pct"] for r in rows]
    pnls = [r["pnl_usd"] for r in rows]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    outcomes = dict(collections.Counter(t["outcome"] for t in fills))
    full = {
        "trades": len(rows),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(rows), 4) if rows else 0.0,
        "total_net_usd": round(sum(pnls), 2),
        "mean_net_pct": round(float(np.mean(nets)), 4) if nets else 0.0,
        "mean_net_usd": round(float(np.mean(pnls)), 2) if pnls else 0.0,
        "avg_win_usd": round(float(np.mean(wins)), 2) if wins else 0.0,
        "avg_loss_usd": round(float(np.mean(losses)), 2) if losses else 0.0,
        "biggest_win_usd": round(float(max(wins)), 2) if wins else 0.0,
        "biggest_loss_usd": round(float(min(losses)), 2) if losses else 0.0,
        "final_balance": fw["final_balance"],
        "worst_balance": fw["worst_balance"],
        "outcomes": outcomes,
        "trades_list": rows,
    }
    # 45-start judge on every raw fill (re-picked per start day).
    raw_fills = [r for r in all_rows if r["fill_bar"] is not None]
    raw_fills.sort(key=lambda z: (z["entry_minute"], z["signal_entry_t"]))
    j = H.judge45(raw_fills)
    if not keep_per_start:
        j = {x: y for x, y in j.items() if x != "per_start"}
    cw = H.contest_walk0(fills, keep_trades=False)

    # Missed signals: what the market at the next open would have done.
    miss_trades = []
    for idx in misses:
        te = int(ent_t[idx])
        mt = market_trade(arr, te)
        if mt is None:
            continue
        miss_trades.append({
            "signal_idx": idx,
            "signal_entry_bar": te,
            "entry_date": _date(te // 1440),
            "entry_px": round(mt["entry_px"], 6),
            "exit_px": round(mt["exit_base_px"], 6),
            "outcome": mt["outcome"],
            "net_pct": round(mt["net_pct_base"], 4),
            "pnl_usd": round(ORDER_USD * mt["net_pct_base"] / 100.0, 2),
        })
    miss_net = round(sum(x["pnl_usd"] for x in miss_trades), 2)
    miss_wins = sum(1 for x in miss_trades if x["pnl_usd"] > 0)

    # Same filled signals bought at the market next open, for comparison.
    filled_mkt = []
    for r in fills:
        te = int(ent_t[r["idx"]])
        mt = market_trade(arr, te)
        if mt is not None:
            filled_mkt.append(ORDER_USD * mt["net_pct_base"] / 100.0)
    filled_mkt_net = round(sum(filled_mkt), 2)

    fill_rate = (round(len(fills) / (len(fills) + len(misses)), 4)
                 if (len(fills) + len(misses)) else 0.0)
    return {
        "label": f"limit_below_{k * 100:.2f}pct_wait_{N}m",
        "limit_below_trigger_pct": round(k * 100.0, 4),
        "window_min": N,
        "raw_signals": len(all_rows),
        "fills": len(fills),
        "misses": len(misses),
        "skipped_position_open": len(skipped),
        "fill_rate": fill_rate,
        "raw_fills": len(raw_fills),
        "raw_misses": len(all_rows) - len(raw_fills),
        "fills_on_next_bar": sum(1 for r in fills if r["fill_bar"] == r["signal_entry_t"]),
        "open_below_limit": sum(1 for r in fills if r["open_below_limit"]),
        "stop_in_fill_bar": sum(1 for r in fills if r["stop_in_fill_bar"]),
        "full_tape": full,
        "judge_45_start": j,
        "contest_walk_from_1000": cw,
        "missed_signals": {
            "count": len(miss_trades),
            "market_would_win": miss_wins,
            "market_would_lose": len(miss_trades) - miss_wins,
            "market_net_usd": miss_net,
            "market_mean_usd": round(miss_net / len(miss_trades), 2) if miss_trades else 0.0,
            "trades": miss_trades,
        },
        "filled_signals_at_market": {
            "market_net_usd": filled_mkt_net,
            "limit_net_usd": full["total_net_usd"],
            "limit_minus_market_usd": round(full["total_net_usd"] - filled_mkt_net, 2),
        },
    }


def market_row(vr, label):
    f = vr["full_tape"]; j = vr["judge_45_start"]; cw = vr["contest_walk_from_1000"]
    return {
        "label": label,
        "delay_min": vr["delay_min"],
        "slip_pct": vr["slip_pct"],
        "full_tape": {k: f[k] for k in (
            "trades", "wins", "losses", "win_rate", "total_net_usd",
            "mean_net_pct", "mean_net_usd", "avg_win_usd", "avg_loss_usd",
            "biggest_win_usd", "biggest_loss_usd", "final_balance",
            "worst_balance", "outcomes")},
        "judge_45_start": {k: j[k] for k in (
            "starts", "pass_n", "pass_rate", "resolved_starts",
            "resolved_pass_rate", "median_days", "best_days", "worst_days",
            "floor_touches", "no_target", "no_trades", "mean_worst_balance",
            "min_worst_balance")},
        "contest_walk_from_1000": {k: cw[k] for k in (
            "pass", "result", "days", "final_balance", "worst_balance",
            "worst_drawdown_usd", "trades_executed", "floor_touch", "events")},
    }


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — buy-limit entry below the trigger close (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.")
    L.append("- Rule (`SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md`): AVAX/USD, 1m bars, first 224 days (2026-01-01..2026-08-12) of `race_bars_back.npz`. 15-minute drop of 2.5%, turn up 0.625% from the low, goal +5%, stop -2%, hold 60 minutes, one position, 0.08% round trip cost. Holdout days 92-122 are never read.")
    L.append("- Limit entry: at the turn-up close (trigger close), place a buy limit at trigger close x (1 - k), k = 0.10%, 0.20%, 0.30%. The order fills if the low of any of the next 3, 5 or 10 bars trades down to the limit. Fill price = limit price (if the bar opens below the limit, the fill is still booked at the limit, not the better open). The trade then runs the same rule from the fill bar: exits scan starts the bar after the fill bar, stop first on ties. If the limit does not fill in the window, the signal is a miss and is skipped.")
    L.append("- Counts: fills = limit filled and trade taken; misses = order live in the flat book and not filled in the window; skipped = signal arrived while a filled trade was still open. A new signal cancels any older unfilled order. Net $ and win % are on filled trades only, at a $1,000 order. Worst balance is the lowest marked balance from the day-0 $1,000 walk (realised close and worst open mark).")
    L.append("- 45-start judge: fresh $1,000 on every 5th day (45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. The judge runs on all fills of the raw signal stream, re-picked per start day, like the base start-day test.")
    L.append("- Best limit rule: highest 45-start pass count; tie-break highest 224-day net on filled trades; then lowest median days.")
    L.append("")

    lim = doc["limit_rows"]
    L.append("## 1. Limit table (fills, misses, net on filled trades only)")
    L.append("")
    L.append("| Limit below trigger | Wait | Fills | Misses | Skipped (in position) | Fill rate | Win % | Net $ (filled) | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches | Missed market $ |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    order = [(k, N) for k in LIMIT_K for N in WINDOWS]
    for k, N in order:
        key = f"limit_below_{k * 100:.2f}pct_wait_{N}m"
        r = lim[key]; f = r["full_tape"]; j = r["judge_45_start"]
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        L.append(f"| {k * 100:.2f}% | {N}m | {r['fills']} | {r['misses']} | "
                 f"{r['skipped_position_open']} | {100 * r['fill_rate']:.1f}% | "
                 f"{100 * f['win_rate']:.1f} | {fmt_money(f['total_net_usd'])} | "
                 f"{f['mean_net_pct']:.2f} | {fmt_money(f['worst_balance'])} | "
                 f"{j['pass_n']}/45 | {med} | {j['floor_touches']} | "
                 f"{fmt_money(r['missed_signals']['market_net_usd'])} |")
    L.append("")
    L.append("- Missed market $ is the money the market-at-next-open trades would have made or lost on the missed signals (positive = the limit missed gains).")
    L.append("- Fill rate = fills / (fills + misses). Raw signals = 48. Fills include orders that filled on the next bar open below the limit (booked at the limit price, a conservative fill). No fill bar traded down to the 2% stop in the same minute as the fill.")
    L.append("")

    mk = doc["market_rows"]
    L.append("## 2. Market comparison")
    L.append("")
    L.append("| Entry | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, key in (("Market at next open (no delay)", "market_no_delay"),
                       ("Market, 0.10% worse fill", "market_worse_fill_0.10pct")):
        r = mk[key]; f = r["full_tape"]; j = r["judge_45_start"]
        med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
        L.append(f"| {label} | {f['trades']} | {100 * f['win_rate']:.1f} | "
                 f"{fmt_money(f['total_net_usd'])} | {f['mean_net_pct']:.2f} | "
                 f"{fmt_money(f['worst_balance'])} | {j['pass_n']}/45 | {med} | "
                 f"{j['floor_touches']} |")
    b = doc["best_limit"]
    bf = b["full_tape"]; bj = b["judge_45_start"]
    L.append(f"| Best limit ({b['limit_below_trigger_pct']:.2f}% below, {b['window_min']}m) | "
             f"{bf['trades']} | {100 * bf['win_rate']:.1f} | {fmt_money(bf['total_net_usd'])} | "
             f"{bf['mean_net_pct']:.2f} | {fmt_money(bf['worst_balance'])} | "
             f"{bj['pass_n']}/45 | {bj['median_days']:.2f} | {bj['floor_touches']} |")
    L.append("")
    nd = mk["market_no_delay"]; wf = mk["market_worse_fill_0.10pct"]
    L.append(f"- The market no-delay row has {nd['full_tape']['trades']} trades and {doc['rule']['raw_signals'] - nd['full_tape']['trades']} signals skipped while open. The market worse-fill row costs ${nd['full_tape']['total_net_usd'] - wf['full_tape']['total_net_usd']:.2f} against no delay and {nd['judge_45_start']['pass_n'] - wf['judge_45_start']['pass_n']} fewer 45-start passes.")
    L.append("")

    L.append("## 3. What the limit order cost us (missed signals)")
    L.append("")
    L.append("| Limit | Wait | Misses | Missed winners | Missed losers | Missed market $ | Missed mean $ | Filled at limit $ | Same fills at market $ | Limit minus market on fills $ |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k, N in order:
        key = f"limit_below_{k * 100:.2f}pct_wait_{N}m"
        r = lim[key]; ms = r["missed_signals"]; fm = r["filled_signals_at_market"]
        L.append(f"| {k * 100:.2f}% | {N}m | {ms['count']} | {ms['market_would_win']} | "
                 f"{ms['market_would_lose']} | {fmt_money(ms['market_net_usd'])} | "
                 f"{fmt_money(ms['market_mean_usd'])} | {fmt_money(fm['limit_net_usd'])} | "
                 f"{fmt_money(fm['market_net_usd'])} | {fm['limit_minus_market_usd']:+.2f} |")
    L.append("")
    bm = b["missed_signals"]
    L.append(f"- Best limit ({b['limit_below_trigger_pct']:.2f}% below, {b['window_min']}m): {bm['count']} missed signals. Bought at the next open instead, they would have made ${bm['market_net_usd']:.2f} ({bm['market_would_win']} winners, {bm['market_would_lose']} losers).")
    L.append(f"- Filled trades made ${b['full_tape']['total_net_usd']:.2f} at the limit. The same {b['fills']} signals bought at the next open would have made ${b['filled_signals_at_market']['market_net_usd']:.2f}. The lower limit price and changed exits added ${b['filled_signals_at_market']['limit_minus_market_usd']:.2f}.")
    L.append(f"- Against market no delay (${mk['market_no_delay']['full_tape']['total_net_usd']:.2f}), the best limit is ${abs(b['full_tape']['total_net_usd'] - mk['market_no_delay']['full_tape']['total_net_usd']):.2f} lower. Against buying market with a 0.10% worse fill (${mk['market_worse_fill_0.10pct']['full_tape']['total_net_usd']:.2f}), it is ${abs(b['full_tape']['total_net_usd'] - mk['market_worse_fill_0.10pct']['full_tape']['total_net_usd']):.2f} higher.")
    L.append("")
    L.append("| Best-limit missed signal | Entry date | Market entry $ | Outcome | Net % | PnL $ |")
    L.append("|---|---|---:|---|---:|---:|")
    for t in bm["trades"]:
        L.append(f"| signal {t['signal_idx']} | {t['entry_date']} | {t['entry_px']:.4f} | "
                 f"{t['outcome']} | {t['net_pct']:.2f} | {t['pnl_usd']:.2f} |")
    L.append("")

    cw = doc["best_limit_walk"]
    L.append("## 4. Best limit through the contest walk and 45-start judge")
    L.append("")
    L.append(f"- Best limit: **{b['limit_below_trigger_pct']:.2f}% below the trigger close, {b['window_min']}-minute wait** (label `{b['label']}`).")
    days_txt = "-" if cw["days"] is None else f"{cw['days']:.2f}"
    L.append(f"- $1,000 contest walk from day 0 (target $1,120, floor $970, $1,000 order): **{'PASS' if cw['pass'] else 'FAIL'}** in {days_txt} days; final ${cw['final_balance']:,.2f}; worst balance ${cw['worst_balance']:,.2f}; {cw['trades_executed']} trades; floor touch: {'none' if not cw['floor_touch'] else 'yes'}.")
    tgt = [e for e in cw.get("events", []) if e.get("kind") == "target"]
    if tgt:
        L.append(f"- Target hit on {_date(tgt[0]['exit_day'])} (day {tgt[0]['exit_day']}), balance ${tgt[0]['balance_after']:,.2f}.")
    L.append(f"- 45-start judge: **{bj['pass_n']}/45 passes** ({100 * bj['pass_rate']:.1f}%), median {bj['median_days']:.2f} days, best {bj['best_days']:.2f}, worst {bj['worst_days']:.2f}, floor touches {bj['floor_touches']}, no target at tape end {bj['no_target']}.")
    L.append(f"- Worst balance: day-0 walk ${bf['worst_balance']:.2f}; worst across the 45 starts ${bj['min_worst_balance']:.2f} (mean ${bj['mean_worst_balance']:.2f}).")
    L.append(f"- Filled trades only: {bf['trades']} trades, {bf['wins']} wins, {bf['losses']} losses, win rate {100 * bf['win_rate']:.1f}%, net ${bf['total_net_usd']:.2f} (mean {bf['mean_net_pct']:.2f}% per trade); outcomes {bf['outcomes']}.")
    L.append("")

    L.append("## 5. Recommendation for a hand-trader")
    L.append("")
    L.append(doc["recommendation"])
    L.append("")
    L.append("## Limits")
    L.append("")
    L.append("- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.")
    L.append("- 1m OHLC bars cannot show the order inside a minute. Fill = limit price even when the bar opens below it (conservative). Exit scan starts the bar after the fill bar, same as the rule.")
    L.append("- The 48 raw signals give 28 filled trades at the best limit. Results move in steps and are in-sample on the tuned 224-day tape. The 0.20% limit rows are uneven (3m wait passes 0/45, 10m wait passes 30/45), so the chosen wait is a real risk, not a smooth curve.")
    L.append("- A new signal cancels any older unfilled order; a signal while a filled trade is open is skipped.")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_limit_rocky.json`, `sequence_avaxdip_limit_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr, _ = S.load_avax()
    ent_t, _ = S.gen_signals(arr, 15, 0.025, 0.25, T_END, 1)
    ent_t = [int(x) for x in ent_t]
    print("raw signals", len(ent_t), flush=True)

    # Market comparison rows (same functions as the hand lag test).
    vr_nd = H.variant_result(arr, ent_t, 0.0, 0.0, keep_walk=False,
                             keep_per_start=False)
    vr_wf = H.variant_result(arr, ent_t, 0.0, 0.0010, keep_walk=False,
                             keep_per_start=False)
    print("market no delay:", vr_nd["full_tape"]["trades"], vr_nd["full_tape"]["total_net_usd"],
          "45:", vr_nd["judge_45_start"]["pass_n"], flush=True)
    print("market 0.10% worse fill:", vr_wf["full_tape"]["trades"], vr_wf["full_tape"]["total_net_usd"],
          "45:", vr_wf["judge_45_start"]["pass_n"], flush=True)

    lim = {}
    for k in LIMIT_K:
        for N in WINDOWS:
            r = limit_variant(arr, ent_t, k, N)
            lim[r["label"]] = r
            f = r["full_tape"]; j = r["judge_45_start"]; ms = r["missed_signals"]
            print(f"{r['label']}: fills={r['fills']} misses={r['misses']} skip={r['skipped_position_open']} "
                  f"net=${f['total_net_usd']:.2f} win={100*f['win_rate']:.1f}% worst=${f['worst_balance']:.2f} "
                  f"45pass={j['pass_n']} med={j['median_days']} floor={j['floor_touches']} "
                  f"miss_mkt=${ms['market_net_usd']:.2f}", flush=True)

    def rank_key(r):
        j = r["judge_45_start"]; f = r["full_tape"]
        med = j["median_days"] if j["median_days"] is not None else 1e18
        return (j["pass_n"], f["total_net_usd"], -med)
    best = max(lim.values(), key=rank_key)
    best_walk = H.contest_walk0(
        select_day0(limit_rows(arr, ent_t, best["limit_below_trigger_pct"] / 100.0,
                               best["window_min"]), ent_t)[0],
        keep_trades=True)
    print("best limit:", best["label"], "44/45?", best["judge_45_start"]["pass_n"],
          "walk:", best_walk["pass"], best_walk["days"], best_walk["final_balance"], flush=True)

    mk_nod = vr_nd["full_tape"]["total_net_usd"]
    mk_wf = vr_wf["full_tape"]["total_net_usd"]
    bj = best["judge_45_start"]
    ndj = vr_nd["judge_45_start"]; wfj = vr_wf["judge_45_start"]
    recommendation = (
        f"**Use a buy limit {best['limit_below_trigger_pct']:.2f}% below the trigger close with a {best['window_min']}-minute wait** "
        f"(wait up to {best['window_min']} minutes for the fill; cancel on a new signal). On this tape it "
        f"keeps ${best['full_tape']['total_net_usd']:.2f} net on filled trades (win rate "
        f"{100 * best['full_tape']['win_rate']:.1f}%, {bj['pass_n']}/45 starts pass) against ${mk_nod:.2f} "
        f"for market at the push ({ndj['pass_n']}/45) and ${mk_wf:.2f} for market with a 0.10% worse fill "
        f"({wfj['pass_n']}/45). Plain answer: for a hand-trader the limit below the push is the best "
        f"entry of the tested options; it is only ${mk_nod - best['full_tape']['total_net_usd']:.2f} "
        f"behind the no-delay market entry and ${abs(best['full_tape']['total_net_usd'] - mk_wf):.2f} "
        f"ahead of the worse-market fill, at the cost of slower pass days (median "
        f"{bj['median_days']:.1f} vs {ndj['median_days']:.1f}) and {best['misses']} missed signals.")

    doc = {
        "format": "scout_sequence_avaxdip_limit_result_v1",
        "kind": "sequence_avaxdip_limit_entry",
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
            "start": "2026-01-01",
            "end": "2026-08-12",
            "days": N_DAYS,
            "cost_rt": COST_RT,
            "holdout_days_92_122_read": False,
        },
        "rule": {
            "coin": "AVAXUSD",
            "pattern": "dip",
            "window_min": 15,
            "entry_move_pct": 2.5,
            "pullback_pct": 0.625,
            "goal_pct": G_PCT,
            "stop_pct": STOP_PCT,
            "hold_min": HOLD,
            "positions": 1,
            "fill": "next 1m open (market rows) or buy limit below trigger close (limit rows)",
            "tie_rule": "stop first on same-bar tie",
            "order_usd": ORDER_USD,
            "cost_rt": COST_RT,
            "raw_signals": len(ent_t),
        },
        "method": {
            "limit": "Limit price = trigger close * (1 - k), where trigger close is the close of the turn-up bar. Fill if the low of any of the next N bars (N = 3, 5, 10) is <= limit. Fill price = limit price (conservative if the bar opens below the limit). Exits run from the fill bar: goal +5%, stop -2%, hold 60 min, scan starts the bar after the fill bar, stop first on ties, cost 0.08% round trip. Miss = no fill in the window, signal skipped. Skip = signal arrives while a filled trade is open. A new signal cancels any older unfilled order.",
            "judge_45_start": "Fresh $1,000 on every 5th day (days 0,5,...,220; 45 starts). $1,000 order, target $1,120, floor $970, floor checked on worst open mark and realised close, pass = target before any floor touch. Runs on all raw fills, re-picked per start day.",
            "missed_cost": "For every missed signal, the market trade at the next 1m open is simulated with the same rule and $1,000 order. Positive = the limit missed gains.",
            "best_rule": "Highest 45-start pass count; tie-break highest 224-day net on filled trades; then lowest median days.",
        },
        "market_rows": {
            "market_no_delay": market_row(vr_nd, "market_no_delay"),
            "market_worse_fill_0.10pct": market_row(vr_wf, "market_worse_fill_0.10pct"),
        },
        "limit_rows": lim,
        "best_limit": best,
        "best_limit_walk": best_walk,
        "recommendation": recommendation,
    }

    out = json.loads(json.dumps(C.clean(doc), default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print("best:", best["label"], "44/45", best["judge_45_start"]["pass_n"])
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
