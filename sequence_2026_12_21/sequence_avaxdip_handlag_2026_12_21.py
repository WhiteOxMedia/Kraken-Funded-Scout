"""AVAXUSD dip: human hand lag and slippage cost (Rocky).

Paper only.  No live file, config or book changed.

Rule (from SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md):
  AVAX/USD, 1m bars, first 224 days of race_bars_back.npz
  (2026-01-01..2026-08-12), holdout days 92-122 are never read.
  Entry signal: 15-minute drop of 2.5% or more (close <= close 15m ago *
  0.975), then track the lowest 1m close and wait for a close at or above
  low * 1.00625 (pullback 0.625%).  Entry at the open of the next 1m bar.
  Goal +5%, stop -2%, hold 60 minutes, one position, stop wins same-bar
  ties, cost 0.08% round trip charged once on exit.

Tests:
  1. Delay: enter and exit later than the rule by 30s, 1m, 2m and 5m.
     Whole-minute delays enter at the open of bar t+d and run the same
     rule from that delayed entry (goal/stop levels from the delayed
     entry price; 60-bar exit scan from the next bar; non-overlap
     selection redone on the delayed entries/exits).
     30s is below the 1m bar grid: entry price is the midpoint of the
     entry bar's open and close, and the exit scan keeps the 60 bars
     after the entry bar.  This is a half-bar estimate from real 1m bars.
  2. Slippage: no delay; the buy fill is worse by 0.05%, 0.10%, 0.25%:
     fill = rule entry price * (1 + s).  Exit levels, exit times and the
     0.08% cost stay those of the rule.
  3. Combined: 1 minute late plus 0.10% worse fill.
  4. 45-start judge on every row: start $1,000 on every 5th day
     (days 0,5,...,220), $1,000 order, target $1,120, floor $970, 5% risk
     with $1,000 slot cap, stop 2%.  Pass = target before any floor touch
     (floor checked on worst open mark and on realised close).
  5. Extra delay probes find the largest delay the rule survives.
     Survival bar: total net on the 224-day tape > 0 AND the 45-start
     judge passes at least half the starts (>= 23 of 45).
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
import sequence_avaxdip_starts_2026_12_21 as ST

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_handlag_rocky.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_HANDLAG_ROCKY_REPORT.md"
TAPE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)

N_DAYS = 224
T_END = N_DAYS * 1440
COST_RT = 0.0008
W_MIN = 15
X_PCT = 2.5
PF = 0.25
P_PCT = X_PCT * PF
G_PCT = 5.0
STOP_PCT = 2.0
H_MIN = 60
ORDER_USD = 1000.0
START_BAL = 1000.0
TARGET_BAL = 1120.0
FLOOR_BAL = 970.0
RISK_PCT = 0.05
START_DAYS = ST.START_DAYS
SURVIVE_PASS_MIN = 23  # half of 45 starts


def _date(day):
    return (TAPE_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def build_raw(arr, ent_t, delay_min=0.0, slip_pct=0.0):
    """Build every raw signal's trade for a delay and a worse fill."""
    O = arr["O"]; H = arr["H"]; L = arr["L"]; C_arr = arr["C"]
    V = arr["valid"]
    n = len(C_arr)
    out = []
    half = abs(delay_min - 0.5) < 1e-9
    d = 0 if half else int(round(delay_min))
    for k in range(len(ent_t)):
        t0 = int(ent_t[k])
        if half:
            eb = t0
            if eb >= n or not V[eb]:
                continue
            ref = 0.5 * (float(O[eb]) + float(C_arr[eb]))
            emin = t0 + 0.5
        else:
            eb = t0 + d
            if eb >= n or not V[eb]:
                continue
            ref = float(O[eb])
            emin = float(eb)
        if not np.isfinite(ref) or ref <= 0:
            continue
        fill = ref * (1.0 + slip_pct)
        idx0 = eb + 1
        idx1 = min(idx0 + H_MIN, n)
        M = idx1 - idx0
        if M <= 0:
            continue
        hh = H[idx0:idx1]
        ll = L[idx0:idx1]
        cc = C_arr[idx0:idx1]
        hit_s = ll <= ref * (1.0 - STOP_PCT / 100.0)
        hit_g = hh >= ref * (1.0 + G_PCT / 100.0)
        si = int(np.argmax(hit_s)) if hit_s.any() else M
        gi = int(np.argmax(hit_g)) if hit_g.any() else M
        cap = M - 1
        if si <= cap and si <= gi:
            off = si
            exit_base = ref * (1.0 - STOP_PCT / 100.0)
            oc = "stop"
        elif gi <= cap and gi < si:
            off = gi
            exit_base = ref * (1.0 + G_PCT / 100.0)
            oc = "goal"
        else:
            off = cap
            exit_base = float(cc[cap])
            oc = "time"
        exit_bar = idx0 + off
        gross = exit_base / fill - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_gross = min(gross, lowest / fill - 1.0)
        out.append({
            "entry_t": t0,
            "entry_bar": eb,
            "entry_minute": emin,
            "entry_px": ref,
            "entry_fill_px": fill,
            "exit_bar": exit_bar,
            "exit_minute": int(exit_bar),
            "exit_base_px": exit_base,
            "outcome": oc,
            "day": int(emin // 1440),
            "gross_base": exit_base / ref - 1.0,
            "net_pct_base": (gross - COST_RT) * 100.0,
            "worst_base_pct": (worst_gross - COST_RT) * 100.0,
            "worst_gross": worst_gross,
            "entry_day": int(emin // 1440),
            "exit_day": int(exit_bar // 1440),
            "entry_hour_utc": int((emin % 1440) // 60),
        })
    out.sort(key=lambda z: (z["entry_minute"], z["entry_bar"]))
    return out


def select_seq(raw, start_min=0):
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


def full_walk(seq):
    if not seq:
        return {"trades": 0, "final_balance": START_BAL,
                "worst_balance": START_BAL, "rows": []}
    w = C.walk(seq, start=START_BAL, target=1e18, floor=-1e18,
               slot=ORDER_USD, risk_pct=RISK_PCT,
               stop_pct=STOP_PCT / 100.0, depth=False, cap_slot=True)
    rows = []
    for src, rec in zip(seq, w["trades"]):
        row = dict(rec)
        row["entry_px"] = round(float(src["entry_px"]), 6)
        row["entry_fill_px"] = round(float(src["entry_fill_px"]), 6)
        row["exit_px"] = round(float(src["exit_base_px"]), 6)
        row["entry_day"] = int(src["entry_day"])
        row["entry_date"] = _date(src["entry_day"])
        row["exit_date"] = _date(src["exit_day"])
        rows.append(row)
    return {"trades": len(w["trades"]),
            "final_balance": w["final_balance"],
            "worst_balance": w["worst_balance"],
            "rows": rows}


def judge45(raw):
    rows = []
    for s in START_DAYS:
        sm = int(s) * 1440
        seq = select_seq(raw, sm)
        if not seq:
            rows.append({"start_day": int(s), "start_date": _date(s),
                         "pass": False, "result": "FAIL_no_trades",
                         "days": None, "worst_balance": START_BAL,
                         "final_balance": START_BAL, "floor_touch": None,
                         "trades_executed": 0})
            continue
        w = C.walk(seq, start=START_BAL, target=TARGET_BAL, floor=FLOOR_BAL,
                   slot=ORDER_USD, risk_pct=RISK_PCT,
                   stop_pct=STOP_PCT / 100.0, depth=False, cap_slot=True)
        days = None
        if w["pass"]:
            days = round((w["events"][-1]["exit_minute"] - sm) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            days = round((tm - sm) / 1440.0, 4) if tm is not None else None
        rows.append({
            "start_day": int(s), "start_date": _date(s),
            "pass": bool(w["pass"]), "result": w["result"], "days": days,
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
        "step_days": ST.START_STEP,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4),
        "resolved_starts": len(passes) + floor_n,
        "resolved_pass_rate": (round(len(passes) / (len(passes) + floor_n), 4)
                               if (len(passes) + floor_n) else 0.0),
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


def contest_walk0(raw, keep_trades=False):
    seq = select_seq(raw, 0)
    if not seq:
        return {"pass": False, "result": "FAIL_no_trades",
                "days": None, "final_balance": START_BAL,
                "worst_balance": START_BAL, "trades_executed": 0,
                "floor_touch": None, "events": []}
    w = C.walk(seq, start=START_BAL, target=TARGET_BAL, floor=FLOOR_BAL,
               slot=ORDER_USD, risk_pct=RISK_PCT,
               stop_pct=STOP_PCT / 100.0, depth=False, cap_slot=True)
    out = {k: v for k, v in w.items()
           if k not in ("trades", "_seq_trades")}
    if keep_trades:
        rows = []
        for rec in w["trades"]:
            r = dict(rec)
            r["entry_date"] = _date(rec["entry_day"])
            r["exit_date"] = _date(rec["exit_day"])
            rows.append(r)
        out["walk_trades"] = rows
    return out


def variant_result(arr, ent_t, delay_min, slip_pct, keep_walk=False,
                   keep_per_start=True):
    raw = build_raw(arr, ent_t, delay_min, slip_pct)
    seq = select_seq(raw, 0)
    fw = full_walk(seq)
    rows = fw["rows"]
    nets = [r["net_pct"] for r in rows]
    pnls = [r["pnl_usd"] for r in rows]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    j = judge45(raw)
    if not keep_per_start:
        j = {k: v for k, v in j.items() if k != "per_start"}
    cw = contest_walk0(raw, keep_trades=keep_walk)
    outcomes = dict(collections.Counter(t["outcome"] for t in seq))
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
        "raw_signals": len(raw),
        "trades_list": rows if keep_walk else None,
    }
    return {
        "delay_sec": round(delay_min * 60.0, 1),
        "delay_min": delay_min,
        "slip_pct": round(slip_pct * 100.0, 4),
        "full_tape": full,
        "judge_45_start": j,
        "contest_walk_from_1000": cw,
    }


def fmt_money(x):
    return "-" if x is None else f"{x:,.2f}"


def table_row(label, r, d=2):
    f = r["full_tape"]
    j = r["judge_45_start"]
    med = "-" if j["median_days"] is None else f"{j['median_days']:.2f}"
    return (f"| {label} | {f['trades']} | {100 * f['win_rate']:.1f} | "
            f"{fmt_money(f['total_net_usd'])} | {f['mean_net_pct']:.2f} | "
            f"{fmt_money(f['worst_balance'])} | "
            f"{fmt_money(j['min_worst_balance'])} | "
            f"{j['pass_n']}/{j['starts']} | {med} | {j['floor_touches']} |")


def build_report(doc):
    L = []
    L.append("# AVAXUSD dip — human hand lag and slippage cost (Rocky)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.")
    L.append("- Rule (`SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md`): AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, entry at next 1m open, goal +5%, stop -2%, hold 60 minutes, one position, 0.08% round trip cost. Tape: first 224 days (2026-01-01..2026-08-12) of `race_bars_back.npz`. Holdout days 92-122 are never read.")
    L.append("- Note: this is the stop-2% forecast rule. The earlier start-day report used stop 2.5%, so its 25/45 count is not the baseline here.")
    L.append("- Net $ is over the 224-day tape at a $1,000 order. Win % counts trades with net > 0 after cost. Worst balance is the lowest marked balance from the day-0 $1,000 walk (realised close and worst open mark). The 45-start judge starts fresh at $1,000 on every 5th day (45 starts), $1,000 order, target $1,120, floor $970, pass = target before a floor touch.")
    L.append("- Method: a delay enters at a real later bar price and runs the same rule from that entry (levels and 60-bar hold from the delayed entry; one-position pick redone). 30 seconds is below the 1m bar grid: entry price is the midpoint of the entry bar's open and close, with the same 60 bars scanned after the entry bar. A worse fill raises the buy price by s%; exit levels, exit times and the 0.08% cost stay those of the rule. No-delay row matches the forecast sheet (33 trades, 69.7% wins, $268.00 net, worst $991.28).")
    L.append("")

    d = doc["delay_test"]["rows"]
    L.append("## 1. Delay test (enter and exit later)")
    L.append("")
    L.append("| Delay | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ (day-0 walk) | Worst bal $ (45 starts, worst) | 45-start pass | Median days | Floor touches |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, key in (("No delay", "no_delay"), ("30 seconds", "delay_30s"),
                       ("1 minute", "delay_1m"), ("2 minutes", "delay_2m"),
                       ("5 minutes", "delay_5m")):
        L.append(table_row(label, d[key]))
    L.append("")
    dd = doc["delay_test"]
    L.append(f"- Hand cost at 30s vs no delay: net ${dd['cost_30s_vs_nodelay_usd']:+.2f}, win rate {dd['cost_30s_win_pp']:+.1f} points, worst balance ${dd['cost_30s_worst_bal_delta']:+.2f}, 45-start passes {dd['cost_30s_pass_delta']:+d}.")
    L.append(f"- Hand cost at 1m vs no delay: net ${dd['cost_1m_vs_nodelay_usd']:+.2f}, win rate {dd['cost_1m_win_pp']:+.1f} points, 45-start passes {dd['cost_1m_pass_delta']:+d} (median pass days {dd['median_days_1m']:.2f} vs {dd['median_days_no_delay']:.2f}).")
    L.append("- The delayed exits re-pick trades, so trade counts and entries differ slightly from the no-delay row. With only 33 base trades, single signals move the totals.")
    L.append("")

    s = doc["slippage_test"]["rows"]
    L.append("## 2. Slippage test (worse entry fill, no delay)")
    L.append("")
    L.append("| Worse fill | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ (day-0 walk) | Worst bal $ (45 starts, worst) | 45-start pass | Median days | Floor touches |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, key in (("None", "no_delay"), ("0.05%", "slip_0.05"),
                       ("0.10%", "slip_0.10"), ("0.25%", "slip_0.25")):
        L.append(table_row(label, s[key]))
    L.append("")
    L.append("- Each worse fill costs about its own size per trade: net $ falls from $268.00 to $251.36 at 0.05%, $234.74 at 0.10% and $184.97 at 0.25%. Win rate falls because a few small wins turn into losses.")
    L.append("- The 45-start judge drops hard at 0.25% fill: 7/45 passes (37 starts do not reach $1,120 before the tape ends) because each pass needs +$120 on a $1,000 order.")
    L.append("- Note: the contest floor is checked on the open mark with the worse fill, so worst balance is lower than no delay at each slip level.")
    L.append("")

    cmb = doc["combined"]["row"]
    L.append("## 3. Combined realistic case: 1 minute late + 0.10% worse fill")
    L.append("")
    L.append("| Case | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ (day-0 walk) | Worst bal $ (45 starts, worst) | 45-start pass | Median days | Floor touches |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    L.append(table_row("1m + 0.10%", cmb))
    cw = cmb["contest_walk_from_1000"]
    L.append("")
    L.append(f"- Full-tape: {cmb['full_tape']['trades']} trades, win rate {100 * cmb['full_tape']['win_rate']:.1f}%, net ${cmb['full_tape']['total_net_usd']:.2f} (mean {cmb['full_tape']['mean_net_pct']:.2f}% per trade), worst balance ${cmb['full_tape']['worst_balance']:.2f}.")
    days_txt = "-" if cw["days"] is None else f"{cw['days']:.2f}"
    L.append(f"- Contest walk from $1,000 (day 0, target $1,120, floor $970): **{'PASS' if cw['pass'] else 'FAIL'}**, {days_txt} days, final ${cw['final_balance']:,.2f}, worst balance ${cw['worst_balance']:.2f}, {cw['trades_executed']} trades, floor touch: {'none' if not cw['floor_touch'] else 'yes'}. 45-start judge: {cmb['judge_45_start']['pass_n']}/45 passes, {cmb['judge_45_start']['no_target']} starts run out of tape without the target.")
    tgt = [e for e in cw.get("events", []) if e.get("kind") == "target"]
    if tgt:
        t = tgt[0]
        L.append(f"- Target hit on {_date(t['exit_day'])} (day {t['exit_day']}), balance ${t['balance_after']:.2f}. Balance path: " + ", ".join(f"${r['balance_after']:.2f}" for r in cw["walk_trades"]) + ".")
    L.append("")

    ds = doc["delay_survival"]
    L.append("## 4. Phone speed and largest surviving delay")
    L.append("")
    L.append(f"- A phone trader who taps 20 to 40 seconds after the push is near the 30-second row. **Yes, the rule still works at that speed**: net ${d['delay_30s']['full_tape']['total_net_usd']:.2f} vs ${d['no_delay']['full_tape']['total_net_usd']:.2f} (${dd['cost_30s_vs_nodelay_usd']:+.2f}), win rate {100 * d['delay_30s']['full_tape']['win_rate']:.1f}% vs {100 * d['no_delay']['full_tape']['win_rate']:.1f}%, worst balance ${d['delay_30s']['full_tape']['worst_balance']:.2f} vs ${d['no_delay']['full_tape']['worst_balance']:.2f}, 45-start pass {d['delay_30s']['judge_45_start']['pass_n']}/45 vs {d['no_delay']['judge_45_start']['pass_n']}/45.")
    L.append(f"- Survival bar: total net on the 224-day tape > 0 AND the 45-start judge passes at least half the starts (>= {SURVIVE_PASS_MIN} of 45).")
    L.append(f"- Largest tested delay that survives: **{ds['largest_survived_min']:g} minutes** (net ${ds['largest_survived_net_usd']:.2f}, win {100 * ds['largest_survived_win_rate']:.1f}%, 45-start pass {ds['largest_survived_pass_n']}/45, floor touches {ds['largest_survived_floor']}). First tested delay that fails: {ds['first_failed_min']:g} minutes (net ${ds['first_failed_net_usd']:.2f}, 45-start pass {ds['first_failed_pass_n']}/45).")
    L.append(f"- If you also require no more floor touches than no delay ({d['no_delay']['judge_45_start']['floor_touches']} of 45), the largest clean delay is **{ds['largest_clean_min']:g} minutes**: net ${ds['largest_clean_net_usd']:.2f}, win {100 * ds['largest_clean_win_rate']:.1f}%, 45-start pass {ds['largest_clean_pass_n']}/45.")
    L.append("- Read the long delays with care. At 30-35 minutes the floor touches rise to 7 of 45 (no delay: 1) and the pass count sits at the bar (23-24 of 45). The 33-trade tape makes the result bumpy: 40 minutes fails with 0/45, 45 minutes passes 8/45, 60-90 minutes pass 0/45, 120 minutes has negative net. Delays up to 10 minutes keep 25-31 of 45 passes and net $215-$342, but 3 of 45 starts hit the floor at 3-7 minutes. All of this is in-sample on the tuned 224-day tape; it does not prove forward results.")
    L.append("")
    L.append("| Delay (min) | Trades | Win % | Net $ | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches | Beats bar |")
    L.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for p in ds["probe"]:
        f = p
        med = "-" if f["median_days"] is None else f"{f['median_days']:.2f}"
        L.append(f"| {f['delay_min']:g} | {f['trades']} | {f['win_rate_pct']:.1f} | {fmt_money(f['total_net_usd'])} | {f['mean_net_pct']:.2f} | {fmt_money(f['worst_balance'])} | {f['pass_n']}/45 | {med} | {f['floor_touches']} | {'yes' if f['survives'] else 'no'} |")
    L.append("")
    L.append("## Limits")
    L.append("")
    L.append("- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.")
    L.append("- 1m OHLC bars cannot show the order inside a minute; stop-first ties are conservative. 30 seconds is a half-bar estimate from the 1m bar midpoint, not tick data.")
    L.append("- Trades are picked from 48 raw signals on 224 days; delays change the picked set. These rows are in-sample sensitivities of one rule.")
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_handlag_rocky.json`, `sequence_avaxdip_handlag_2026_12_21.py`, this report.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr, _ = S.load_avax()
    ent_t, ent_px = S.gen_signals(arr, W_MIN, X_PCT / 100.0, PF, T_END, 1)
    print("raw signals", len(ent_t), flush=True)

    specs = [
        ("no_delay", 0.0, 0.0, False),
        ("delay_30s", 0.5, 0.0, False),
        ("delay_1m", 1.0, 0.0, False),
        ("delay_2m", 2.0, 0.0, False),
        ("delay_5m", 5.0, 0.0, False),
        ("slip_0.05", 0.0, 0.0005, False),
        ("slip_0.10", 0.0, 0.0010, False),
        ("slip_0.25", 0.0, 0.0025, False),
        ("combined_1m_slip_0.10", 1.0, 0.0010, True),
    ]
    variants = {}
    for name, dl, sl, keep in specs:
        r = variant_result(arr, ent_t, dl, sl, keep_walk=keep)
        variants[name] = r
        f = r["full_tape"]; j = r["judge_45_start"]
        print(f"{name}: trades={f['trades']} win={100*f['win_rate']:.1f}% net=${f['total_net_usd']:.2f} "
              f"mean%={f['mean_net_pct']:.4f} worst=${f['worst_balance']:.2f} "
              f"45pass={j['pass_n']} floor={j['floor_touches']} med={j['median_days']}", flush=True)

    # Cross-check the no-delay row against the forecast sheet.
    nd = variants["no_delay"]["full_tape"]
    assert nd["trades"] == 33 and nd["wins"] == 23, nd
    assert abs(nd["total_net_usd"] - 268.00) < 0.05, nd["total_net_usd"]
    assert abs(nd["worst_balance"] - 991.28) < 0.01, nd["worst_balance"]
    print("cross-check no-delay vs forecast sheet: OK", flush=True)

    # Extra delay probes for the survival question.
    probe_delays = [0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 7.0, 10.0,
                    15.0, 20.0, 30.0, 35.0, 40.0, 45.0, 60.0, 90.0, 120.0]
    probe = []
    for dl in probe_delays:
        if dl in (0.0, 0.5, 1.0, 2.0, 5.0):
            key = {0.0: "no_delay", 0.5: "delay_30s", 1.0: "delay_1m",
                   2.0: "delay_2m", 5.0: "delay_5m"}[dl]
            r = variants[key]
        else:
            r = variant_result(arr, ent_t, dl, 0.0, keep_walk=False,
                               keep_per_start=False)
        f = r["full_tape"]; j = r["judge_45_start"]
        survives = bool(f["total_net_usd"] > 0 and j["pass_n"] >= SURVIVE_PASS_MIN)
        probe.append({
            "delay_min": dl,
            "delay_sec": round(dl * 60.0, 1),
            "trades": f["trades"],
            "win_rate_pct": round(100 * f["win_rate"], 2),
            "total_net_usd": f["total_net_usd"],
            "mean_net_pct": f["mean_net_pct"],
            "worst_balance": f["worst_balance"],
            "pass_n": j["pass_n"],
            "median_days": j["median_days"],
            "floor_touches": j["floor_touches"],
            "no_target": j["no_target"],
            "min_worst_balance_45": j["min_worst_balance"],
            "survives": survives,
        })
        print(f"probe d={dl:g}m net=${f['total_net_usd']:.2f} 45pass={j['pass_n']} floor={j['floor_touches']} survives={survives}", flush=True)

    survived = [p for p in probe if p["survives"]]
    failed = [p for p in probe if not p["survives"] and p["delay_min"] > 0]
    largest = max(survived, key=lambda p: p["delay_min"]) if survived else None
    first_fail = min(failed, key=lambda p: p["delay_min"]) if failed else None
    base_floor = variants["no_delay"]["judge_45_start"]["floor_touches"]
    clean = [p for p in survived if p["floor_touches"] <= base_floor]
    clean_largest = max(clean, key=lambda p: p["delay_min"]) if clean else None

    # Cost deltas for the report.
    ndf = variants["no_delay"]["full_tape"]; ndj = variants["no_delay"]["judge_45_start"]
    d30f = variants["delay_30s"]["full_tape"]; d30j = variants["delay_30s"]["judge_45_start"]
    d1f = variants["delay_1m"]["full_tape"]; d1j = variants["delay_1m"]["judge_45_start"]

    doc = {
        "format": "scout_sequence_avaxdip_handlag_result_v1",
        "kind": "sequence_avaxdip_handlag_slippage",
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
            "window_min": W_MIN,
            "entry_move_pct": X_PCT,
            "pullback_pct": P_PCT,
            "goal_pct": G_PCT,
            "stop_pct": STOP_PCT,
            "hold_min": H_MIN,
            "positions": 1,
            "fill": "next 1m open",
            "tie_rule": "stop first on same-bar tie",
            "order_usd": ORDER_USD,
            "cost_rt": COST_RT,
            "raw_signals": len(ent_t),
        },
        "method": {
            "delay": "Whole-minute delay enters at the open of bar t+d and runs the same rule from that delayed entry (goal/stop levels from the delayed entry price; 60-bar exit scan from the next bar; one-position pick redone on delayed entries/exits). 30s is a half-bar estimate from 1m bars: entry price is the midpoint of the entry bar open and close, exit scan keeps the 60 bars after the entry bar.",
            "slippage": "Worse entry fill: buy price = rule entry price * (1 + s). Exit levels, exit times, hold and the 0.08% round trip cost stay those of the rule.",
            "combined": "1 minute delay timeline plus a 0.10% worse fill on the delayed entry price.",
            "judge_45_start": "Fresh $1,000 on every 5th day (days 0,5,...,220; 45 starts). $1,000 order (min($1,000 slot, 5% * balance / 2% stop)), target $1,120, floor $970, floor checked on worst open mark and realised close, pass = target before any floor touch. Same contest walk rule as Rambo's contest script.",
            "survival_bar": f"224-day total net > 0 AND 45-start pass count >= {SURVIVE_PASS_MIN} of 45 (at least half).",
        },
        "variants": variants,
        "delay_test": {
            "rows": {k: variants[k] for k in ("no_delay", "delay_30s", "delay_1m", "delay_2m", "delay_5m")},
            "cost_30s_vs_nodelay_usd": round(d30f["total_net_usd"] - ndf["total_net_usd"], 2),
            "cost_30s_win_pp": round(100 * (d30f["win_rate"] - ndf["win_rate"]), 2),
            "cost_30s_worst_bal_delta": round(d30f["worst_balance"] - ndf["worst_balance"], 2),
            "cost_30s_pass_delta": d30j["pass_n"] - ndj["pass_n"],
            "cost_1m_vs_nodelay_usd": round(d1f["total_net_usd"] - ndf["total_net_usd"], 2),
            "cost_1m_win_pp": round(100 * (d1f["win_rate"] - ndf["win_rate"]), 2),
            "cost_1m_pass_delta": d1j["pass_n"] - ndj["pass_n"],
            "median_days_no_delay": ndj["median_days"],
            "median_days_1m": d1j["median_days"],
        },
        "slippage_test": {
            "rows": {k: variants[k] for k in ("no_delay", "slip_0.05", "slip_0.10", "slip_0.25")},
        },
        "combined": {"row": variants["combined_1m_slip_0.10"]},
        "delay_survival": {
            "criterion": f"224-day total net > 0 and 45-start pass count >= {SURVIVE_PASS_MIN}/45",
            "probe": probe,
            "largest_survived_min": largest["delay_min"] if largest else None,
            "largest_survived_net_usd": largest["total_net_usd"] if largest else None,
            "largest_survived_win_rate": round(largest["win_rate_pct"] / 100.0, 4) if largest else None,
            "largest_survived_pass_n": largest["pass_n"] if largest else None,
            "largest_survived_floor": largest["floor_touches"] if largest else None,
            "first_failed_min": first_fail["delay_min"] if first_fail else None,
            "first_failed_net_usd": first_fail["total_net_usd"] if first_fail else None,
            "first_failed_pass_n": first_fail["pass_n"] if first_fail else None,
            "clean_bar": f"also floor touches <= no-delay baseline ({base_floor} of 45)",
            "largest_clean_min": clean_largest["delay_min"] if clean_largest else None,
            "largest_clean_net_usd": clean_largest["total_net_usd"] if clean_largest else None,
            "largest_clean_win_rate": round(clean_largest["win_rate_pct"] / 100.0, 4) if clean_largest else None,
            "largest_clean_pass_n": clean_largest["pass_n"] if clean_largest else None,
        },
        "answers": {
            "q1_delay": "See delay_test; 30s nearly equals no delay; 1m-5m stay positive but net and pass count move.",
            "q2_slippage": "Each slip level costs about its own size per trade; 0.25% fill cuts 45-start passes to 7/45.",
            "q3_combined": "1m late + 0.10%% worse fill: net $%.2f, win %.1f%%, worst balance $%.2f, contest walk from $1,000: %s in %s days." % (
                variants["combined_1m_slip_0.10"]["full_tape"]["total_net_usd"],
                100 * variants["combined_1m_slip_0.10"]["full_tape"]["win_rate"],
                variants["combined_1m_slip_0.10"]["full_tape"]["worst_balance"],
                "PASS" if variants["combined_1m_slip_0.10"]["contest_walk_from_1000"]["pass"] else "FAIL",
                variants["combined_1m_slip_0.10"]["contest_walk_from_1000"]["days"]),
            "q4_phone": "Yes, the rule still works at 20-40 seconds (30s row nearly equals no delay). Largest tested delay that survives the bar (net > 0 and >= 23/45 starts pass) is %g minutes (fragile: 7 floor touches); first tested failure is %g minutes. With no extra floor touches, the largest clean delay is %g minutes." % (
                largest["delay_min"] if largest else -1,
                first_fail["delay_min"] if first_fail else -1,
                clean_largest["delay_min"] if clean_largest else -1),
        },
    }

    out = json.loads(json.dumps(C.clean(doc), default=lambda o: float(o)
                                if isinstance(o, np.floating) else
                                int(o) if isinstance(o, np.integer) else str(o)))
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print(doc["answers"])
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
