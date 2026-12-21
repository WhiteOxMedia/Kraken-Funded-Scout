"""ZECUSD dip full chain, same checks as the earlier AVAX dip chain.

Batch: rambo (Rambo).  Paper only.  No live file changed.  No book started.

Tape: race_bars_back.npz, first 224 days 2026-01-01..2026-08-12 (main tape),
tune half days 0-111, test half days 112-223; 1m bars.
Fixed setting: ZECUSD dip W5, X3% (so P=0.25*X=0.75%), goal 3%, stop 3%,
hold cap 240 min, one position, 5% risk, cost 0.08% round trip, entry next
1m open.  Main-tape halves fixed row from revalidation:
tune 1.0258%/14 trades, test 0.1716%/35 trades.

Checks:
  1. Contest walk from $1,000, $10k, $25k, $100k with each tier's slot and
     depth fill for 25k/100k.  Target +12%, floor -3%; floor checked on
     worst open mark and realised close.
  2. Start-day judge: 45 starts every 5th day (days 0,5,...,220), $1,000,
     5% risk, $1,000 slot cap, target $1,120, floor $970.
  3. Controls: 20 day-block shuffles of ZEC (primary: real entry times on
     shuffled prices; secondary: whole rule rerun on shuffled ZEC), plus the
     same ZEC dip rule on AVAXUSD and SOLUSD (45-start judge + 1k contest).
  4. Exit sweep: goals 3,4,5,6,8%; stops 2,3%; trail off vs 1% (active after
     +2% gain); every row judged on the 45 starts.
  5. Trade shape at $1k path: average win/loss, biggest loss, longest losing
     run, worst drawdown.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

import sequence_avaxdip_tiers_2026_12_21 as S
import sequence_avaxdip_contest_2026_12_21 as C
import sequence_avaxdip_starts_2026_12_21 as ST

HERE = Path(__file__).resolve().parent
TAPE = HERE / "race_bars_back.npz"
META = HERE / "race_tape_back.json"
PREV_REVAL = HERE / "sweep_out" / "sequence_unseen39_revalidate_rambo.json"
OUT_JSON = HERE / "sweep_out" / "sequence_zecdip_full_rambo.json"
OUT_MD = HERE / "SEQUENCE_ZECDIP_FULL_RAMBO_REPORT.md"

COIN = "ZECUSD"
COIN_IDX = 12  # ZECUSD index in race_tape_back.json coin list
PATTERN = "dip"
PAT_IDX = 1  # ("hump", "dip")
W_MIN = 5
X_PCT = 3.0
P_FRAC = 0.25
G_PCT = 3.0
H_MIN = 240
COST_RT = S.COST_RT
TAPE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
N_DAYS = S.N_DAYS           # 224
TUNE_DAYS = N_DAYS // 2    # 112
T_END = S.T_END            # 322560
START_STEP = 5
START_DAYS = list(range(0, N_DAYS, START_STEP))  # 45 starts, 0..220
N_SHUFFLES = S.N_SHUFFLES  # 20
SHUFFLE_BASE_SEED = S.SHUFFLE_BASE_SEED
TRAIL_AFTER_PCT = 2.0

TIERS = {
    "1k": dict(start=1000.0, target=1120.0, floor=970.0, slot=1000.0,
               depth=False),
    "10k": dict(start=10000.0, target=11200.0, floor=9700.0, slot=5000.0,
                depth=False),
    "25k": dict(start=25000.0, target=28000.0, floor=24250.0, slot=5000.0,
                depth=True),
    "100k": dict(start=100000.0, target=112000.0, floor=97000.0, slot=5000.0,
                 depth=True),
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def date_of(day):
    return (TAPE_START + timedelta(days=int(day))).strftime("%Y-%m-%d")


def load_coin(name):
    """Load main tape coin arrays (same as ST.load_coin)."""
    return ST.load_coin(name)


def attach_fields(raw, arr):
    raw = sorted(raw, key=lambda z: (z["entry_minute"], z["entry_t"]))
    for t in raw:
        i0 = int(t["entry_t"]) + 1
        i1 = int(t["exit_bar"]) + 1
        lo = float(np.min(arr["L"][i0:i1]))
        wg = min(t["gross_base"], lo / t["entry_px"] - 1.0)
        t["worst_base_pct"] = (wg - COST_RT) * 100.0
        t["worst_gross"] = wg
        t["entry_day"] = int(t["entry_minute"] // 1440)
        t["exit_day"] = int(t["exit_minute"] // 1440)
        t["entry_hour_utc"] = int((t["entry_minute"] % 1440) // 60)
    return raw


def build_seq_zec(arr, W=W_MIN, X=X_PCT, pf=P_FRAC, G=G_PCT, H=H_MIN):
    raw = S.simulate_detailed(arr, W, X, pf, G, H, T_END, 1)
    raw = attach_fields(raw, arr)
    seq = []
    last_exit = -1
    for t in raw:
        if t["entry_minute"] < last_exit:
            continue
        seq.append(t)
        last_exit = t["exit_minute"]
    return raw, seq


def start_day_test(raw, stop_pct, label=COIN):
    rows = []
    for s in START_DAYS:
        start_min = int(s) * 1440
        seq = ST.select_seq(raw, start_min)
        if not seq:
            rows.append({
                "start_day": int(s), "start_date": date_of(s),
                "pass": False, "result": "FAIL_no_trades",
                "days": None, "worst_balance": 1000.0,
                "floor_touch": None, "trades_executed": 0,
                "final_balance": 1000.0,
            })
            continue
        w = C.walk(seq, start=1000.0, target=1120.0, floor=970.0,
                   slot=1000.0, risk_pct=0.05, stop_pct=stop_pct,
                   depth=False, cap_slot=True)
        days = None
        if w["pass"] and w["events"]:
            ex = w["events"][-1].get("exit_minute")
            if ex is not None:
                days = round((ex - start_min) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            if tm is not None:
                days = round((tm - start_min) / 1440.0, 4)
        rows.append({
            "start_day": int(s), "start_date": date_of(s),
            "pass": bool(w["pass"]), "result": w["result"],
            "days": days, "worst_balance": w["worst_balance"],
            "floor_touch": w["floor_touch"],
            "trades_executed": w["trades_executed"],
            "final_balance": w["final_balance"],
            "most_trades_one_day": w["most_trades_one_day"],
        })
    passes = [r for r in rows if r["pass"]]
    pd = [r["days"] for r in passes if r["days"] is not None]
    floor_n = sum(1 for r in rows if r["floor_touch"] is not None)
    no_trades = sum(1 for r in rows if r["result"] == "FAIL_no_trades")
    no_target = sum(1 for r in rows if r["result"] == "FAIL_no_target")
    return {
        "label": label,
        "starts": len(rows),
        "step_days": START_STEP,
        "pass_n": len(passes),
        "pass_rate": round(len(passes) / len(rows), 4) if rows else 0.0,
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
            [r["worst_balance"] for r in rows])), 2) if rows else None,
        "min_worst_balance": round(float(min(
            r["worst_balance"] for r in rows)), 2) if rows else None,
        "per_start": rows,
    }


def trades_on_shuffled_prices(sh, real_raw):
    """Real ZEC dip entry times; entry/exit path from shuffled ZEC bars."""
    O_l = sh["O"].tolist()
    H_l = sh["H"].tolist()
    L_l = sh["L"].tolist()
    C_l = sh["C"].tolist()
    X = X_PCT / 100.0
    G = G_PCT / 100.0
    Hb = int(H_MIN)
    out = []
    for src in real_raw:
        t = int(src["entry_t"])
        if t >= T_END or not np.isfinite(O_l[t]) or O_l[t] <= 0:
            continue
        px = float(O_l[t])
        idx0 = t + 1
        idx1 = min(idx0 + Hb, T_END)
        M = idx1 - idx0
        if M <= 0:
            continue
        si = M
        gi = M
        for j in range(M):
            lo = L_l[idx0 + j]
            hi = H_l[idx0 + j]
            if si == M and lo <= px * (1.0 - X):
                si = j
            if gi == M and hi >= px * (1.0 + G):
                gi = j
            if si != M and gi != M:
                break
        cap = M - 1
        if si <= cap and si <= gi:
            off = si
            exit_base = px * (1.0 - X)
            oc = "stop"
        elif gi <= cap and gi < si:
            off = gi
            exit_base = px * (1.0 + G)
            oc = "goal"
        else:
            off = cap
            exit_base = float(C_l[idx0 + cap])
            oc = "time"
        exit_bar = idx0 + off
        tnew = {
            "entry_t": t, "entry_minute": t, "entry_px": px,
            "entry_bar_high": float(H_l[t]),
            "entry_bar_low": float(L_l[t]),
            "entry_bar_vol": float(sh["V"][t]),
            "exit_bar": exit_bar, "exit_minute": exit_bar,
            "exit_base_px": exit_base,
            "exit_bar_high": float(H_l[exit_bar]),
            "exit_bar_low": float(L_l[exit_bar]),
            "exit_bar_vol": float(sh["V"][exit_bar]),
            "outcome": oc, "day": int(t // 1440),
            "gross_base": exit_base / px - 1.0,
            "net_pct_base": (exit_base / px - 1.0 - COST_RT) * 100.0,
        }
        out.append(attach_fields_one(tnew, sh))
    out.sort(key=lambda z: (z["entry_minute"], z["entry_t"]))
    return out


def attach_fields_one(t, arr):
    i0 = int(t["entry_t"]) + 1
    i1 = int(t["exit_bar"]) + 1
    lo = float(np.min(arr["L"][i0:i1]))
    wg = min(t["gross_base"], lo / t["entry_px"] - 1.0)
    t["worst_base_pct"] = (wg - COST_RT) * 100.0
    t["worst_gross"] = wg
    t["entry_day"] = int(t["entry_minute"] // 1440)
    t["exit_day"] = int(t["exit_minute"] // 1440)
    t["entry_hour_utc"] = int((t["entry_minute"] % 1440) // 60)
    return t


def rng_for(rep):
    return np.random.default_rng(
        SHUFFLE_BASE_SEED + 100003 * COIN_IDX + 1009 * PAT_IDX + 97 * rep)


def entry_times_zec(arr, X_pct=X_PCT, pf=P_FRAC):
    ts, pxs = S.gen_signals(arr, W_MIN, float(X_pct) / 100.0, pf, T_END, 1)
    order = np.argsort(ts, kind="stable")
    return ts[order], pxs[order]


def simulate_exits_zec(arr, ent_t, ent_px, goal_pct, stop_pct,
                       trail_pct=None, hold_min=H_MIN):
    H_arr = arr["H"]; L_arr = arr["L"]; C_arr = arr["C"]
    V_arr = arr["V"]; O_arr = arr["O"]
    G = float(goal_pct) / 100.0
    X = float(stop_pct) / 100.0
    trail_on = trail_pct is not None
    tr = float(trail_pct) / 100.0 if trail_on else 0.0
    ta = float(TRAIL_AFTER_PCT) / 100.0
    out = []
    for ti in range(len(ent_t)):
        t = int(ent_t[ti])
        px = float(ent_px[ti])
        if t < 0 or t >= T_END or not np.isfinite(px) or px <= 0:
            continue
        idx0 = t + 1
        idx1 = min(idx0 + int(hold_min), T_END)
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
        gross = exit_base / px - 1.0
        lowest = float(np.min(ll[:off + 1]))
        worst_gross = min(gross, lowest / px - 1.0)
        out.append({
            "entry_t": t, "entry_minute": t, "entry_px": px,
            "entry_bar_high": float(H_arr[t]),
            "entry_bar_low": float(L_arr[t]),
            "entry_bar_vol": float(V_arr[t]),
            "exit_bar": exit_bar, "exit_minute": exit_bar,
            "exit_base_px": exit_base,
            "exit_bar_high": float(H_arr[exit_bar]),
            "exit_bar_low": float(L_arr[exit_bar]),
            "exit_bar_vol": float(V_arr[exit_bar]),
            "outcome": oc, "day": int(t // 1440),
            "gross_base": gross,
            "net_pct_base": (gross - COST_RT) * 100.0,
            "worst_base_pct": (worst_gross - COST_RT) * 100.0,
            "worst_gross": worst_gross,
            "entry_day": int(t // 1440),
            "exit_day": int(exit_bar // 1440),
            "entry_hour_utc": int((t % 1440) // 60),
        })
    out.sort(key=lambda z: (z["entry_minute"], z["entry_t"]))
    return out


def judge_exit_row(raw, stop_pct):
    rows = []
    all_sizes = []
    for s in START_DAYS:
        start_min = int(s) * 1440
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
                   slot=1000.0, risk_pct=0.05, stop_pct=stop_pct,
                   depth=False, cap_slot=True)
        days = None
        if w["pass"] and w["events"]:
            ex = w["events"][-1].get("exit_minute")
            if ex is not None:
                days = round((ex - start_min) / 1440.0, 4)
        elif w["floor_touch"]:
            ft = w["floor_touch"]
            tm = (ft.get("exit_minute") if ft.get("at") == "close"
                  else ft.get("entry_minute"))
            if tm is not None:
                days = round((tm - start_min) / 1440.0, 4)
        sizes = [q.get("order_usd") for q in w["trades"]
                 if q.get("order_usd") is not None]
        all_sizes.extend(sizes)
        rows.append({
            "start_day": int(s), "pass": bool(w["pass"]),
            "result": w["result"], "days": days,
            "worst_balance": w["worst_balance"],
            "floor_touch": w["floor_touch"],
            "trades_executed": w["trades_executed"],
            "avg_trade_size": (round(float(np.mean(sizes)), 4)
                               if sizes else None),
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


def setting_label(goal, stop, trail):
    tr = "trail_off" if trail is None else f"trail{trail:.1f}_after2"
    return f"G{goal:g} S{stop:g} {tr}"


def fmt_num(x, digits=2):
    if x is None:
        return "-"
    return f"{x:,.{digits}f}"


def build_report(doc):
    L = []
    L.append("# ZECUSD dip — full chain (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only; no book started; no live file changed.")
    L.append("- Tape: `race_bars_back.npz`, 224 days (2026-01-01..2026-08-12), 1m bars. "
             "Main-tape halves: tune days 0-111, test days 112-223.")
    L.append("- Setup: ZECUSD dip W5 X3% (P=0.25*X=0.75%) goal 3% stop 3% hold 240 min, "
             "one position, 5% risk, cost 0.08% round trip, entry next 1m open.")
    reval = doc.get("baseline_revalidation") or {}
    L.append(f"- Main-tape fixed row: tune {reval.get('tune_net_pct')}% "
             f"({reval.get('tune_trades')} trades), test {reval.get('test_net_pct')}% "
             f"({reval.get('test_trades')} trades).")
    L.append("")
    L.append("## 1. Contest walk per size")
    L.append("")
    L.append("| Size | Start $ | Order rule | Pass | Days | Worst balance $ | Most trades in one day | Final balance $ |")
    L.append("|---|---:|---|---:|---:|---:|---:|---:|")
    for name in ("1k", "10k", "25k", "100k"):
        r = doc["contest"][name]
        if r["depth"]:
            order_txt = "$5,000 slot, depth fill"
        elif name == "10k":
            order_txt = "$5,000 slot, plain fill"
        else:
            order_txt = "$1,000 slot, plain fill"
        L.append(
            f"| {name} | {r['start']:,.0f} | {order_txt} | "
            f"{'PASS' if r['pass'] else 'FAIL'} | {fmt_num(r['days'])} | "
            f"{r['worst_balance']:,.2f} | {r['most_trades_one_day']} | "
            f"{r['final_balance']:,.2f} |")
    L.append("")
    L.append(f"- 1k result: {'PASS' if doc['contest']['1k']['pass'] else 'FAIL'}; "
             f"days {doc['contest']['1k']['days']}; worst ${doc['contest']['1k']['worst_balance']:,.2f}; "
             f"most trades in one day {doc['contest']['1k']['most_trades_one_day']}.")
    L.append(f"- Depth data: {doc['volume_data']['source']}; "
             f"bars_ok={doc['volume_data']['bars_ok']}, "
             f"median dollar volume=${doc['volume_data']['dollar_vol_median']:,.2f}, "
             f"p90=${doc['volume_data']['dollar_vol_p90']:,.2f}.")
    L.append("")
    L.append("## 2. Start-day judge (45 starts, every 5th day)")
    L.append("")
    s = doc["start_day_test"]
    L.append(f"- Passes: **{s['pass_n']} / {s['starts']}** ({s['pass_rate'] * 100:.1f}%).")
    L.append(f"- Median days: **{s['median_days']}**; best {s['best_days']}; worst {s['worst_days']}.")
    L.append(f"- Floor touches: {s['floor_touches']}; no target: {s['no_target']}; "
             f"no trades: {s['no_trades']} (late starts had no signal); "
             f"worst balance ${s['min_worst_balance']:,.2f}.")
    L.append("- Note: at $1,000 the floor buffer is $30; one 3% stop plus 0.08% cost loses about "
             "$30.80, so a start that loses its first trade can touch $970 at once.")
    L.append("")
    L.append("## 3. Controls")
    L.append("")
    L.append(f"- Real ZEC dip: **{s['pass_n']} / {s['starts']}** starts pass, median {s['median_days']} days, "
             f"floor touches {s['floor_touches']}.")
    sh = doc["shuffled_coin"]
    L.append(f"- Shuffled ZEC, 20 day-block shuffles, fixed rule: primary (real entry times, "
             f"shuffled prices) {sh['primary_passes_total']}/{sh['primary_starts_total']} "
             f"starts, mean {sh['primary_pass_mean_per_shuffle']:.2f}/45, "
             f"range {sh['primary_pass_min_per_shuffle']}..{sh['primary_pass_max_per_shuffle']}/45; "
             f"secondary (whole rule rerun) {sh['secondary_passes_total']}/{sh['secondary_starts_total']} "
             f"starts, mean {sh['secondary_pass_mean_per_shuffle']:.2f}/45, "
             f"range {sh['secondary_pass_min_per_shuffle']}..{sh['secondary_pass_max_per_shuffle']}/45.")
    L.append(f"- Control reading: {doc['controls_verdict']}")
    L.append("")
    L.append("| Coin | Rule | Start passes /45 | Median days | Best days | Worst days | Floor touches | 1k contest | 1k days | 1k worst $ |")
    L.append("|---|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for r in doc["neighbour_coins"]:
        L.append(
            f"| {r['coin']} | ZEC dip W5 X3% G3% H240 | "
            f"{r['start_day_test']['pass_n']} / {r['start_day_test']['starts']} | "
            f"{fmt_num(r['start_day_test']['median_days'])} | "
            f"{fmt_num(r['start_day_test']['best_days'])} | "
            f"{fmt_num(r['start_day_test']['worst_days'])} | "
            f"{r['start_day_test']['floor_touches']} | "
            f"{'PASS' if r['contest_1k']['pass'] else 'FAIL'} | "
            f"{fmt_num(r['contest_1k']['days'])} | "
            f"{r['contest_1k']['worst_balance']:,.2f} |")
    L.append("")
    L.append("## 4. Exit sweep on the 45 starts")
    L.append("")
    L.append("| Setting | Median days | Best days | Worst days | Floor touches /45 | Passes /45 |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for r in doc["exit_sweep"]["all_settings"]:
        L.append(
            f"| {r['label']} | {fmt_num(r['median_days'])} | "
            f"{fmt_num(r['best_days'])} | {fmt_num(r['worst_days'])} | "
            f"{r['floor_touches']} | {r['pass_n']} |")
    L.append("")
    ex = doc["exit_sweep"]
    L.append(f"- Baseline: {ex['baseline']['label']} — median {ex['baseline']['median_days']} days, "
             f"floor touches {ex['baseline']['floor_touches']}/45, passes {ex['baseline']['pass_n']}/45.")
    L.append(f"- Chosen: **{ex['chosen']['label']}** — median {ex['chosen']['median_days']} days, "
             f"floor touches {ex['chosen']['floor_touches']}/45, passes {ex['chosen']['pass_n']}/45.")
    L.append(f"- Faster without more floor touches: {ex['faster_without_more_floor']}. {ex['sweep_summary']}")
    L.append("")
    L.append("## 5. Trade shape at $1k")
    L.append("")
    ts = doc["trade_shape_1k"]
    L.append(f"- Trades: {ts['trades']} ({ts['wins']} wins, {ts['losses']} losses)")
    L.append(f"- Average win: ${ts['avg_win_usd']:.2f} ({ts['avg_win_pct']:.2f}%)")
    L.append(f"- Average loss: -${abs(ts['avg_loss_usd']):.2f} ({ts['avg_loss_pct']:.2f}%)")
    L.append(f"- Biggest win: ${ts['biggest_win_usd']:.2f} ({ts['biggest_win_pct']:.2f}%)")
    L.append(f"- Biggest loss: -${abs(ts['biggest_loss_usd']):.2f} ({ts['biggest_loss_pct']:.2f}%)")
    L.append(f"- Longest losing run: {ts['longest_losing_run']}")
    L.append(f"- Worst drawdown (marked): ${ts['worst_drawdown_usd']:.2f}; "
             f"realised: ${ts['worst_drawdown_realised_usd']:.2f} "
             f"({ts['worst_drawdown_pct_of_peak']:.2f}% of $1,000 peak)")
    L.append("")
    L.append("Files: `sweep_out/sequence_zecdip_full_rambo.json`, "
             "`sequence_zecdip_full_2026_12_21.py`, this report. No book started; no live file changed.")
    return "\n".join(L) + "\n"


def main():
    t0 = time.time()
    arr = load_coin(COIN)
    raw_zec, seq_zec = build_seq_zec(arr)

    # Main-tape halves from prior fixed-setting revalidation for context.
    baseline_revalidation = {}
    try:
        prev = json.loads(PREV_REVAL.read_text(encoding="utf-8"))
        for r in prev.get("rows", []):
            if r["coin"] == COIN and r["pattern"] == PATTERN:
                baseline_revalidation = {
                    "tune_trades": r["tune_trades"],
                    "tune_net_pct": r["tune_net_pct"],
                    "test_trades": r["test_trades"],
                    "test_net_pct": r["test_net_pct"],
                    "shuffle_max_pct": r["shuffle_max_pct"],
                    "pass": r["pass"],
                }
                break
    except Exception:
        pass

    # Volume summary for ZEC depth fill.
    ok = arr["valid"]
    vol_ok = arr["V"][ok]
    usd_ok = arr["V"][ok] * arr["C"][ok]
    volume_data = {
        "bars_ok": int(ok.sum()),
        "volume_nonzero_bars": int(np.count_nonzero(arr["V"] > 0)),
        "base_vol_median": round(float(np.median(vol_ok)), 6),
        "dollar_vol_median": round(float(np.median(usd_ok)), 2),
        "dollar_vol_p90": round(float(np.percentile(usd_ok, 90)), 2),
        "dollar_vol_p99": round(float(np.percentile(usd_ok, 99)), 2),
        "frac_bars_usd_ge_5k": round(float((usd_ok >= 5000.0).mean()), 4),
        "frac_bars_usd_ge_25k": round(float((usd_ok >= 25000.0).mean()), 4),
        "frac_bars_usd_ge_100k": round(float((usd_ok >= 100000.0).mean()), 4),
        "source": "race_bars_back.npz ZECUSD_V/OK, Kraken prints_back.db",
    }

    # 1. Contest walks.
    contest = {}
    trades_1k = None
    for name in ("1k", "10k", "25k", "100k"):
        cfg = TIERS[name]
        w = C.walk(seq_zec, start=cfg["start"], target=cfg["target"],
                   floor=cfg["floor"], slot=cfg["slot"], risk_pct=0.05,
                   stop_pct=X_PCT / 100.0, depth=cfg["depth"], cap_slot=True)
        if name == "1k":
            trades_1k = w["trades"]
        row = {k: v for k, v in w.items()
               if k not in ("trades", "_seq_trades")}
        row.update({
            "tier": name, "start": cfg["start"], "target": cfg["target"],
            "floor": cfg["floor"], "slot_usd": cfg["slot"],
            "depth": cfg["depth"], "risk_pct": 0.05,
        })
        contest[name] = row
        print("contest", name, row["pass"], row["result"], row["days"],
              row["worst_balance"], row["final_balance"],
              row["most_trades_one_day"], flush=True)

    trade_shape_1k = C.trade_shape(trades_1k, "1k_path")
    # Full-tape shape for comparison.
    w_full = C.walk(seq_zec, start=1000.0, target=1e18, floor=-1e18,
                    slot=1000.0, risk_pct=0.05, stop_pct=X_PCT / 100.0,
                    depth=False, cap_slot=True)
    trade_shape_full = C.trade_shape(w_full["trades"], "1k_full_tape")
    day_spread_1k = C.day_spread(trades_1k)

    # 2. Start-day judge.
    sd = start_day_test(raw_zec, stop_pct=X_PCT / 100.0, label=COIN)
    print("starts", sd["pass_n"], sd["median_days"], sd["best_days"],
          sd["worst_days"], sd["floor_touches"], flush=True)

    # 3a. Shuffled ZEC (20 shuffles).
    sh_rows = []
    prim_pass, sec_pass = [], []
    prim_days, sec_days = [], []
    for rep in range(N_SHUFFLES):
        rng = rng_for(rep)
        sh = S._shuffle_with_volume(arr, rng)
        raw_prim = trades_on_shuffled_prices(sh, raw_zec)
        sd_p = start_day_test(raw_prim, stop_pct=X_PCT / 100.0,
                              label=f"shuffle_primary_{rep}")
        prim_pass.append(sd_p["pass_n"])
        if sd_p["median_days"] is not None:
            prim_days.append(sd_p["median_days"])
        raw_sec, _seq_sec = build_seq_zec(sh)
        sd_s = start_day_test(raw_sec, stop_pct=X_PCT / 100.0,
                              label=f"shuffle_secondary_{rep}")
        sec_pass.append(sd_s["pass_n"])
        if sd_s["median_days"] is not None:
            sec_days.append(sd_s["median_days"])
        sh_rows.append({
            "rep": rep,
            "primary_pass_n": sd_p["pass_n"],
            "primary_pass_rate": sd_p["pass_rate"],
            "primary_median_days": sd_p["median_days"],
            "primary_best_days": sd_p["best_days"],
            "primary_worst_days": sd_p["worst_days"],
            "primary_floor_touches": sd_p["floor_touches"],
            "secondary_pass_n": sd_s["pass_n"],
            "secondary_pass_rate": sd_s["pass_rate"],
            "secondary_median_days": sd_s["median_days"],
            "secondary_best_days": sd_s["best_days"],
            "secondary_worst_days": sd_s["worst_days"],
            "secondary_floor_touches": sd_s["floor_touches"],
        })
        print("shuffle", rep, sd_p["pass_n"], sd_s["pass_n"], flush=True)
    n_starts = len(START_DAYS)
    shuffled_coin = {
        "runs": N_SHUFFLES,
        "seed_base": SHUFFLE_BASE_SEED,
        "rng_coin_index": COIN_IDX,
        "rng_pattern_index": PAT_IDX,
        "method": ("day-block shuffle inside tune/test halves, stitch at "
                   "previous close (same helper as prior AVAX checks)"),
        "primary_definition": ("real ZEC dip entry times; entry price = "
                               "shuffled O[t]; exits scanned on shuffled "
                               "H/L/C from t+1 with ZEC rule"),
        "secondary_definition": ("whole ZEC dip rule rerun on shuffled ZEC "
                                 "prices"),
        "starts_per_shuffle": n_starts,
        "primary_starts_total": N_SHUFFLES * n_starts,
        "primary_passes_total": int(sum(prim_pass)),
        "primary_pass_mean_per_shuffle": round(float(np.mean(prim_pass)), 3),
        "primary_pass_median_per_shuffle": round(float(np.median(prim_pass)), 3),
        "primary_pass_min_per_shuffle": int(min(prim_pass)),
        "primary_pass_max_per_shuffle": int(max(prim_pass)),
        "primary_median_days_median": (round(float(np.median(prim_days)), 4)
                                       if prim_days else None),
        "secondary_starts_total": N_SHUFFLES * n_starts,
        "secondary_passes_total": int(sum(sec_pass)),
        "secondary_pass_mean_per_shuffle": round(float(np.mean(sec_pass)), 3),
        "secondary_pass_median_per_shuffle": round(float(np.median(sec_pass)), 3),
        "secondary_pass_min_per_shuffle": int(min(sec_pass)),
        "secondary_pass_max_per_shuffle": int(max(sec_pass)),
        "secondary_median_days_median": (round(float(np.median(sec_days)), 4)
                                         if sec_days else None),
        "per_shuffle": sh_rows,
    }

    # 3b. Same ZEC dip rule on AVAX and SOL.
    neighbour_coins = []
    for name in ("AVAXUSD", "SOLUSD"):
        arr_n = load_coin(name)
        raw_n, seq_n = build_seq_zec(arr_n)
        sd_n = start_day_test(raw_n, stop_pct=X_PCT / 100.0, label=name)
        w_n = C.walk(seq_n, start=1000.0, target=1120.0, floor=970.0,
                     slot=1000.0, risk_pct=0.05, stop_pct=X_PCT / 100.0,
                     depth=False, cap_slot=True)
        contest_n = {k: v for k, v in w_n.items()
                     if k not in ("trades", "_seq_trades")}
        contest_n.update({
            "start": 1000.0, "target": 1120.0, "floor": 970.0,
            "slot_usd": 1000.0, "depth": False,
        })
        neighbour_coins.append({
            "coin": name,
            "start_day_test": sd_n,
            "contest_1k": contest_n,
            "raw_signals": len(raw_n),
            "non_overlapping_day0": len(seq_n),
        })
        print("control", name, sd_n["pass_n"], sd_n["median_days"],
              w_n["pass"], w_n["days"], w_n["worst_balance"], flush=True)

    # 4. Exit sweep.
    et, ep = entry_times_zec(arr)
    baseline_label = setting_label(G_PCT, X_PCT, None)
    all_settings = []
    raw_cache = {}
    for goal in (3.0, 4.0, 5.0, 6.0, 8.0):
        for stop in (2.0, 3.0):
            for trail in (None, 1.0):
                key = (goal, stop, trail)
                raw_row = raw_cache.get(key)
                if raw_row is None:
                    raw_row = simulate_exits_zec(arr, et, ep, goal, stop,
                                                 trail, H_MIN)
                    raw_cache[key] = raw_row
                j = judge_exit_row(raw_row, stop / 100.0)
                label = setting_label(goal, stop, trail)
                all_settings.append({
                    "label": label,
                    "category": "baseline" if label == baseline_label else "exit_sweep",
                    "goal_pct": goal, "stop_pct": stop, "trail_pct": trail,
                    "trail_after_pct": (TRAIL_AFTER_PCT
                                        if trail is not None else None),
                    "X_pct": X_PCT, "pullback_frac": P_FRAC,
                    "positions": 1,
                    **j,
                })
                print("exit", label, j["median_days"], j["floor_touches"],
                      j["pass_n"], flush=True)
    base_row = next(r for r in all_settings if r["label"] == baseline_label)
    allowed = [r for r in all_settings
               if r["floor_touches"] <= base_row["floor_touches"]
               and r["median_days"] is not None]
    if allowed:
        chosen = min(allowed, key=lambda r: (
            r["median_days"], r["floor_touches"], -r["pass_n"],
            r["worst_days"] if r["worst_days"] is not None else 1e9))
    else:
        chosen = base_row
    fastest_all = min(
        [r for r in all_settings if r["median_days"] is not None],
        key=lambda r: r["median_days"])
    faster_no_more = bool(
        chosen["median_days"] is not None
        and base_row["median_days"] is not None
        and chosen["median_days"] < base_row["median_days"]
        and chosen["floor_touches"] <= base_row["floor_touches"])
    if faster_no_more:
        sweep_summary = (
            f"Fastest row with floor touches <= baseline ({base_row['floor_touches']}/45) "
            f"is {chosen['label']}: median {chosen['median_days']} days vs "
            f"{base_row['median_days']} baseline, floors {chosen['floor_touches']} vs "
            f"{base_row['floor_touches']}, passes {chosen['pass_n']}/45 vs "
            f"{base_row['pass_n']}/45.")
    else:
        sweep_summary = (
            f"No row is faster than the baseline without more floor touches. "
            f"Baseline median {base_row['median_days']} days, floors "
            f"{base_row['floor_touches']}/45; fastest overall is "
            f"{fastest_all['label']} with median {fastest_all['median_days']} days, "
            f"floors {fastest_all['floor_touches']}/45, passes {fastest_all['pass_n']}/45.")
    exit_sweep = {
        "grid": {"goals_pct": [3.0, 4.0, 5.0, 6.0, 8.0],
                 "stops_pct": [2.0, 3.0],
                 "trails_pct": [None, 1.0],
                 "trail_after_pct": TRAIL_AFTER_PCT,
                 "rows": len(all_settings)},
        "baseline": {k: base_row[k] for k in (
            "label", "goal_pct", "stop_pct", "trail_pct", "median_days",
            "best_days", "worst_days", "floor_touches", "pass_n",
            "avg_trade_size", "min_worst_balance", "total_trades")},
        "chosen": {k: chosen[k] for k in (
            "label", "goal_pct", "stop_pct", "trail_pct", "median_days",
            "best_days", "worst_days", "floor_touches", "pass_n",
            "avg_trade_size", "min_worst_balance", "total_trades")},
        "fastest_overall": {k: fastest_all[k] for k in (
            "label", "goal_pct", "stop_pct", "trail_pct", "median_days",
            "best_days", "worst_days", "floor_touches", "pass_n")},
        "faster_without_more_floor": faster_no_more,
        "sweep_summary": sweep_summary,
        "all_settings": all_settings,
    }

    doc = {
        "format": "scout_sequence_zecdip_full_result_v1",
        "kind": "sequence_zecdip_contest_starts_controls_exits_shape",
        "created_at": now_iso(),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "live_config_changed": False,
        "book_started": False,
        "branch": "sandbox-results",
        "tape": {
            "file": "race_bars_back.npz",
            "start": "2026-01-01",
            "end": "2026-08-12",
            "days": N_DAYS,
            "tune_days": TUNE_DAYS,
            "test_days": N_DAYS - TUNE_DAYS,
            "cost_rt": COST_RT,
        },
        "setup": {
            "coin": COIN,
            "pattern": PATTERN,
            "window_min": W_MIN,
            "entry_move_pct": X_PCT,
            "pullback_frac": P_FRAC,
            "pullback_pct": X_PCT * P_FRAC,
            "stop_pct": X_PCT,
            "goal_pct": G_PCT,
            "hold_min": H_MIN,
            "trail": None,
            "positions": 1,
            "risk_pct": 0.05,
            "entry": "next 1m open; one position at a time",
            "signals_raw": len(raw_zec),
            "signals_non_overlapping": len(seq_zec),
            "overlapping_skipped": len(raw_zec) - len(seq_zec),
        },
        "baseline_revalidation": baseline_revalidation,
        "volume_data": volume_data,
        "contest_rule": {
            "sizing": "notional = min(tier_slot, risk_pct * balance / stop_pct)",
            "risk_pct": 0.05,
            "stop_pct": X_PCT / 100.0,
            "target": "tier_start * 1.12",
            "floor": "tier_start * 0.97",
            "floor_check": "open worst mark and realised close",
            "worst_mark_window": "low from bar after entry through exit bar",
            "depth_fill": ("25k and 100k: qty=order/entry_open; part up to "
                           "ZECUSD_V fills at normal price; excess at entry "
                           "bar high / exit bar low"),
            "depth_data": "race_bars_back.npz ZECUSD_V and ZECUSD_C (Kraken prints)",
            "tiers": {k: v for k, v in TIERS.items()},
        },
        "contest": contest,
        "trade_shape_1k": trade_shape_1k,
        "trade_shape_1k_full_tape": trade_shape_full,
        "day_spread_1k": day_spread_1k,
        "start_day_test": sd,
        "shuffled_coin": shuffled_coin,
        "neighbour_coins": neighbour_coins,
        "controls_summary": (
            f"ZEC dip passes {sd['pass_n']}/45 real starts (median {sd['median_days']} days); "
            f"shuffled ZEC secondary mean {shuffled_coin['secondary_pass_mean_per_shuffle']}/45 "
            f"(max {shuffled_coin['secondary_pass_max_per_shuffle']}); "
            f"primary mean {shuffled_coin['primary_pass_mean_per_shuffle']}/45; "
            + "; ".join(
                f"{r['coin']} {r['start_day_test']['pass_n']}/45"
                for r in neighbour_coins)
            + "."),
        "controls_verdict": None,
        "exit_sweep": exit_sweep,
        "verdict": None,
    }

    # Plain verdict sentence after numbers are known.
    zec_better_than_shuffle = bool(
        sd["pass_n"] > shuffled_coin["primary_pass_max_per_shuffle"]
        and sd["pass_n"] > shuffled_coin["secondary_pass_max_per_shuffle"])
    nbr_best = max(r["start_day_test"]["pass_n"] for r in neighbour_coins)
    if zec_better_than_shuffle and sd["pass_n"] > nbr_best:
        doc["controls_verdict"] = (
            f"ZEC real {sd['pass_n']}/45 beats both shuffled ZEC max and the best "
            f"AVAX/SOL result; the start-day edge belongs to ZEC.")
    else:
        doc["controls_verdict"] = (
            f"ZEC real {sd['pass_n']}/45 is not better than the shuffled ZEC max "
            f"(primary {shuffled_coin['primary_pass_max_per_shuffle']}/45, "
            f"secondary {shuffled_coin['secondary_pass_max_per_shuffle']}/45), and "
            f"AVAX/SOL pass {nbr_best}/45. The start-day edge is not proven to belong "
            f"to ZEC and is not generic across AVAX/SOL; the day-0 1k pass is fragile.")
    c1 = contest["1k"]
    doc["verdict"] = (
        f"1k contest {'PASS' if c1['pass'] else 'FAIL'}"
        + (f" in {c1['days']} days" if c1["pass"] else "")
        + f", worst ${c1['worst_balance']:,.2f}, most trades/day {c1['most_trades_one_day']}; "
        f"45-start {sd['pass_n']}/45 pass, median {sd['median_days']} days, "
        f"floor touches {sd['floor_touches']}; exit sweep winner {chosen['label']} "
        f"(faster without more floors={faster_no_more}); paper only, no live file changed."
    )

    out = C.clean(doc)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(build_report(out), encoding="utf-8")
    print("wrote", OUT_JSON)
    print("wrote", OUT_MD)
    print(doc["verdict"])
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
