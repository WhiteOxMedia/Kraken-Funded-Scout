"""AVAX dip entry sweep with the exit fixed (Rambo).

Batch: Rambo. Paper only. sent:false. No live rule, book, console field,
live job, live data, cache, push or phone push changed.

Scope: AVAXUSD only, Kraken Scout watch-row path, full $1,000 slot, one
position, no swap.  Exit fixed at goal +5%, stop -2%, hold 90 minutes
(wait cap also 90 minutes, same as the real watch-row harness).  Entry
is the only thing that changes.

One dial at a time around the current entry:
  current = window 15m, dip 2.5%, pullback 0.625%, push $0.10.
  * dip window: 10, 15, 30, 60 minutes at 2.5% drop
  * dip size: 1.5%, 2.5%, 3.5%, 5% at 15-minute window
  * pullback from the low: 0.25%, 0.5%, 0.625%, 1.0%, 1.5%
  * push figure on the watch row: $0.10, $1.00, $5.00

Then the best two non-baseline dial changes (from two different dials,
ranked on main passes then net, with qualification) are combined and
tested together.  If no non-baseline change qualifies, the current entry
is already the best.

Qualification: main trades >= 10, main net > $0, and unseen net > $0.
Settings with main trades < 10 are marked THIN (they do not count).
Unseen trades under 10 are marked with * (short unseen sample).
Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970),
floor checked on worst open mark and realised close; pass = target
before any floor touch.  Main 45 starts every 5th day; unseen 39-day
slice full tape and 8 starts the slice allows.

Best rank among qualified settings: main passes, main net, fewer floor
touches, unseen net, fewer main trades.
"""
from __future__ import annotations

import itertools
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_avaxdip_multicoin_headtohead_2026_12_22 as M
import sequence_coin_own_rule_sweep_2026_12_23 as N

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "sweep_out" / "sequence_avaxdip_entry_sweep_rambo.json"
OUT_MD = HERE / "SEQUENCE_AVAXDIP_ENTRY_SWEEP_RAMBO_REPORT.md"

COIN = "AVAXUSD"
N_MAIN = 224
N_UNSEEN = 39
UNSEEN_START = 224
START_STEP = 5
DT_MAIN = M.DT_MAIN
DT_UNSEEN = M.DT_UNSEEN
GOAL = 0.05
STOP = 0.02
HOLD = 90
WAIT_BARS = 90
BASELINE = {"window": 15, "dip": 0.025, "pullback": 0.00625, "push": 0.10}
DIAL_VALUES = {
    "window": [10, 15, 30, 60],
    "dip": [0.015, 0.025, 0.035, 0.05],
    "pullback": [0.0025, 0.005, 0.00625, 0.01, 0.015],
    "push": [0.10, 1.00, 5.00],
}
DIAL_LABELS = {
    "window": "Dip window (minutes)",
    "dip": "Dip size (%)",
    "pullback": "Pullback from low (%)",
    "push": "Push figure ($)",
}


def fmt_money(x):
    return "-" if x is None else f"${x:,.2f}"


def fmt_days(x):
    return "-" if x is None else f"{x:.2f}"


def build_raw_rows(arr, dt_start, w_min, x_frac, p_frac):
    """AVAX dip raw watch rows with swept window, drop size and pullback."""
    C_arr = arr["C"]; O_arr = arr["O"]; V = arr["valid"]
    C_l = C_arr.tolist(); O_l = O_arr.tolist(); V_l = V.tolist()
    n = len(C_l)
    rows = []
    i = w_min
    while i < n - 1:
        if not V_l[i] or not V_l[i - w_min]:
            i += 1
            continue
        if C_l[i] <= C_l[i - w_min] * (1.0 - x_frac) + 1e-12:
            armed = i
            armed_close = C_l[i]
            close_prev = C_l[i - w_min]
            drop_pct = (armed_close / close_prev - 1.0) * 100.0
            low = armed_close
            low_bar = i
            j = i + 1
            while j < n:
                if not V_l[j]:
                    j += 1
                    continue
                cj = C_l[j]
                if cj < low:
                    low = cj
                    low_bar = j
                elif cj >= low * (1.0 + p_frac) - 1e-12:
                    add_bar = j + 1
                    if add_bar >= n or not V_l[add_bar] or O_l[add_bar] <= 0:
                        i = j + 1
                        break
                    rows.append({
                        "coin": COIN,
                        "signal_no": len(rows) + 1,
                        "armed_bar": int(armed),
                        "armed_iso": M._iso(armed, dt_start),
                        "armed_close": float(armed_close),
                        "close_15m_ago": float(close_prev),
                        "drop_pct": drop_pct,
                        "signal_bar": int(j),
                        "signal_iso": M._iso(j, dt_start),
                        "watch_bar": int(j),
                        "watch_price": float(cj),
                        "dip_low": float(low),
                        "low_bar": int(low_bar),
                        "pullback_pct": (cj / low - 1.0) * 100.0,
                    })
                    i = j + 1
                    break
                j += 1
            else:
                break
            continue
        i += 1
    return rows


def build_setting(params, am, au, cost_rt):
    w = params["window"]; x = params["dip"]; p = params["pullback"]
    push = params["push"]
    rm = build_raw_rows(am, DT_MAIN, w, x, p)
    ru = build_raw_rows(au, DT_UNSEEN, w, x, p)
    em = N.push_entries(rm, am, cost_rt, push, WAIT_BARS, DT_MAIN)
    eu = N.push_entries(ru, au, cost_rt, push, WAIT_BARS, DT_UNSEEN)
    cm = []
    cu = []
    for e in em:
        rec = N.exit_for(e, am, GOAL, STOP, HOLD, cost_rt, DT_MAIN)
        if rec is not None:
            cm.append(rec)
    for e in eu:
        rec = N.exit_for(e, au, GOAL, STOP, HOLD, cost_rt, DT_UNSEEN)
        if rec is not None:
            cu.append(rec)
    main_days = list(range(0, N_MAIN, START_STEP))
    unseen_days = list(range(0, N_UNSEEN, START_STEP))
    ev_m = N.evaluate_setting(cm, DT_MAIN, main_days)
    ev_u = N.evaluate_setting(cu, DT_UNSEEN, unseen_days)
    rec = dict(params)
    rec["main"] = ev_m
    rec["unseen"] = ev_u
    rec["qualifies"] = bool(
        ev_m["trades"] >= 10 and ev_m["net_usd"] > 0
        and ev_u["net_usd"] > 0)
    rec["thin_main"] = bool(ev_m["trades"] < 10)
    rec["thin_unseen"] = bool(ev_u["trades"] < 10)
    rec["key"] = setting_key(params)
    return rec


def setting_key(params):
    return (params["window"], params["dip"], params["pullback"], params["push"])


def params_from_key(k):
    return {"window": k[0], "dip": k[1], "pullback": k[2], "push": k[3]}


def plain_rule(params):
    return (
        f"Buy {COIN} after a {params['window']}-minute drop of "
        f"{params['dip']*100:g}% when the 1m close turns up "
        f"{params['pullback']*100:.3f}% from the low, then the watch row "
        f"reaches a ${params['push']:.2f} profit; goal +5%, stop -2%, "
        f"hold 90 minutes."
    )


def rank_key(rec):
    m = rec["main"]; u = rec["unseen"]
    return (m["passes"], m["net_usd"], -m["floor_touches"], u["net_usd"],
            -m["trades"])


def make_row(rec, dial_label=None):
    m = rec["main"]; u = rec["unseen"]
    return {
        "dial": dial_label,
        "window_min": rec["window"],
        "dip_pct": rec["dip"] * 100.0,
        "pullback_pct": rec["pullback"] * 100.0,
        "push_usd": rec["push"],
        "thin_main": rec["thin_main"],
        "thin_unseen": rec["thin_unseen"],
        "qualifies": rec["qualifies"],
        "main": {k: m[k] for k in (
            "passes", "starts", "median_days", "best_days", "worst_days",
            "trades", "wins", "losses", "win_rate", "net_usd",
            "final_balance", "worst_balance", "floor_touches", "no_target",
            "no_trades")},
        "unseen": {k: u[k] for k in (
            "passes", "starts", "median_days", "trades", "wins", "losses",
            "win_rate", "net_usd", "final_balance", "worst_balance",
            "floor_touches", "no_target", "no_trades")},
    }


def main():
    t0 = time.time()
    z = np.load(str(M.TAPE))
    spreads = M.load_spread()
    cost_rt = spreads[COIN]["cost_rt"]
    am = M.load_coin_slice(z, COIN, 0, N_MAIN)
    au = M.load_coin_slice(z, COIN, UNSEEN_START, N_UNSEEN)

    cache = {}

    def get(params):
        k = setting_key(params)
        if k not in cache:
            cache[k] = build_setting(params, am, au, cost_rt)
        return cache[k]

    # One dial at a time around baseline.
    single = []
    seen = set()
    for dial, values in DIAL_VALUES.items():
        for val in values:
            params = dict(BASELINE)
            params[dial] = val
            k = setting_key(params)
            rec = get(params)
            rec = dict(rec)
            rec["dial_group"] = dial
            single.append(rec)
            seen.add(k)
    baseline_rec = get(BASELINE)
    print(f"baseline: pass {baseline_rec['main']['passes']}/45 "
          f"med {baseline_rec['main']['median_days']} "
          f"net {baseline_rec['main']['net_usd']} "
          f"trades {baseline_rec['main']['trades']} "
          f"worst {baseline_rec['main']['worst_balance']} "
          f"floor {baseline_rec['main']['floor_touches']} | "
          f"unseen net {baseline_rec['unseen']['net_usd']} "
          f"trades {baseline_rec['unseen']['trades']} "
          f"worst {baseline_rec['unseen']['worst_balance']} "
          f"pass8 {baseline_rec['unseen']['passes']}/8 "
          f"floor8 {baseline_rec['unseen']['floor_touches']}", flush=True)
    for rec in single:
        m = rec["main"]; u = rec["unseen"]
        print(f"{rec['dial_group']:8s} W{rec['window']:>2} X{rec['dip']*100:>4g}% "
              f"P{rec['pullback']*100:>5.3g}% ${rec['push']:>4.2f} | "
              f"pass {m['passes']}/45 med {m['median_days']} net {m['net_usd']} "
              f"tr {m['trades']}{' THIN' if rec['thin_main'] else ''} "
              f"worst {m['worst_balance']} fl {m['floor_touches']} | "
              f"unseen {u['net_usd']} tr {u['trades']} worst {u['worst_balance']} "
              f"p8 {u['passes']}/8 f8 {u['floor_touches']} Q={rec['qualifies']}",
              flush=True)

    # Pick best two non-baseline single-dial changes from different dials.
    current_k = setting_key(BASELINE)
    nonbase = [r for r in single
               if setting_key({k: r[k] for k in ("window", "dip", "pullback", "push")}) != current_k
               and r["qualifies"]]
    nonbase.sort(key=rank_key, reverse=True)
    chosen_changes = []
    used_dials = set()
    for r in nonbase:
        dial = r["dial_group"]
        if dial in used_dials:
            continue
        chosen_changes.append(r)
        used_dials.add(dial)
        if len(chosen_changes) == 2:
            break
    combo_rec = None
    combo_params = None
    if len(chosen_changes) == 2:
        combo_params = dict(BASELINE)
        for r in chosen_changes:
            dial = r["dial_group"]
            combo_params[dial] = r[dial]
        combo_rec = get(combo_params)
        print(f"combo: {chosen_changes[0]['dial_group']}={chosen_changes[0][chosen_changes[0]['dial_group']]} "
              f"+ {chosen_changes[1]['dial_group']}={chosen_changes[1][chosen_changes[1]['dial_group']]} -> "
              f"pass {combo_rec['main']['passes']}/45 med {combo_rec['main']['median_days']} "
              f"net {combo_rec['main']['net_usd']} tr {combo_rec['main']['trades']} "
              f"worst {combo_rec['main']['worst_balance']} fl {combo_rec['main']['floor_touches']} | "
              f"unseen {combo_rec['unseen']['net_usd']} tr {combo_rec['unseen']['trades']} "
              f"worst {combo_rec['unseen']['worst_balance']} p8 {combo_rec['unseen']['passes']}/8 "
              f"f8 {combo_rec['unseen']['floor_touches']} Q={combo_rec['qualifies']}", flush=True)
    else:
        print("combo: fewer than two qualifying non-baseline changes", flush=True)

    # Verify baseline matches current rule.
    bm = baseline_rec["main"]; bu = baseline_rec["unseen"]
    assert bm["passes"] == 31 and bm["trades"] == 33
    assert abs(bm["net_usd"] - 328.91) < 0.01
    assert abs(bm["worst_balance"] - 997.2477) < 0.01
    assert bm["floor_touches"] == 1
    assert abs(bu["net_usd"] - 100.04) < 0.01 and bu["trades"] == 6
    assert abs(bu["worst_balance"] - 992.7657) < 0.01

    # Best setting among baseline, single-dial, combo.
    candidates = list(single)
    if combo_rec is not None:
        candidates.append(combo_rec)
    qualified = [r for r in candidates if r["qualifies"]]
    best = max(qualified, key=rank_key) if qualified else baseline_rec
    # Better entry: qualified and beats baseline on main passes, or ties passes and beats net.
    better = bool(
        best["qualifies"] and (
            best["main"]["passes"] > bm["passes"] or
            (best["main"]["passes"] == bm["passes"]
             and best["main"]["net_usd"] > bm["net_usd"] + 1e-9)
        ))
    if not better:
        best = baseline_rec

    controls = [
        "AVAXUSD only; real watch-row path; own spread 0.0348% from spread_table.json; full $1,000 slot; one position; no swap.",
        "Exit fixed at goal +5%, stop -2%, hold 90 minutes; wait cap 90 minutes; stop first on ties; timeout at close.",
        "Baseline matches c4e10e4/d400b0b exactly: 15m, 2.5% drop, 0.625% turn-up, $0.10 push -> 31/45, +$328.91 on 33 main trades, +$100.04 on 6 unseen trades.",
        "Qualification: main trades >= 10, main net > $0, unseen net > $0. Main trades < 10 are marked THIN and do not count. Unseen trades < 10 are marked * (short unseen sample).",
        "Best rank: main passes, main net, fewer floor touches, unseen net, fewer main trades. Better entry needs more main passes than baseline, or same passes and more net, while qualified.",
        "Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts; unseen 39-day slice full tape and 8 starts.",
    ]

    single_rows = [make_row(r, r["dial_group"]) for r in single]
    # unique setting rows for report, keep baseline first with "baseline" group
    unique = {}
    for r in single_rows:
        unique[(r["window_min"], r["dip_pct"], r["pullback_pct"], r["push_usd"])] = r
    base_row = dict(next(
        r for r in single_rows
        if (r["window_min"], r["dip_pct"], r["pullback_pct"], r["push_usd"])
        == (15, 2.5, 0.625, 0.10)))
    base_row["dial"] = "baseline"

    doc = {
        "format": "scout_sequence_avaxdip_entry_sweep_result_v1",
        "kind": "sequence_avaxdip_entry_sweep_watchpath_contest",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch": "rambo",
        "worker": "Rambo",
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "live_jobs_touched": False,
        "coin": COIN,
        "exit": {"goal_pct": GOAL * 100, "stop_pct": STOP * 100,
                 "hold_min": HOLD, "wait_cap_min": WAIT_BARS},
        "baseline": {k: BASELINE[k] for k in BASELINE},
        "dial_values": DIAL_VALUES,
        "single_dial_results": single_rows,
        "combo": {
            "changes": [
                {"dial": r["dial_group"], "value": r[r["dial_group"]]}
                for r in chosen_changes
            ],
            "params": combo_params,
            "result": make_row(combo_rec, "best_two_combo") if combo_rec else None,
        },
        "best_entry": make_row(best, "best_entry"),
        "best_params": {k: best[k] for k in BASELINE},
        "best_plain_rule": plain_rule(best),
        "better_than_current": bool(better),
        "verdict": ("better entry found" if better else
                    "current entry is already the best under this sweep"),
        "controls": controls,
    }

    L = []
    L.append("# AVAX dip entry sweep with exit fixed (Rambo)")
    L.append("")
    L.append(f"- Created: {doc['created_at']}")
    L.append("- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, console field, live job, live data, cache, push or phone push changed.")
    L.append("- AVAXUSD only. Real Scout watch-row path: watch close -> row net >= push figure within 90 minutes -> enter at push price. Exit fixed at goal +5%, stop -2%, hold 90 minutes (stop first on tie, timeout at close). Full $1,000 slot, one position, no swap.")
    L.append("- Contest path: $1,000 start, target +12%, floor -3%; floor checked on worst open mark and realised close; pass = target before any floor touch. Main 45 starts every 5th day; unseen 39-day slice full tape and 8 starts.")
    L.append("- Qualification: main trades >= 10, main net > $0, unseen net > $0. Main trades < 10 are marked THIN and do not count. Unseen trades < 10 are marked * (short unseen sample).")
    L.append("")
    L.append("## 1. One dial at a time (baseline = 15m, 2.5% drop, 0.625% pullback, $0.10 push)")
    L.append("")
    L.append("| Dial | Window m | Dip % | Pullback % | Push $ | Main passes | Median days | Main net $ | Main trades | Thin? | Main worst $ | Floor touches | Unseen net $ | Unseen trades | Unseen worst $ | Unseen 8-start passes/floor | Qualifies |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|")
    for r in single_rows:
        m = r["main"]; u = r["unseen"]
        thin = "YES (main<10)" if r["thin_main"] else ("unseen*" if r["thin_unseen"] else "no")
        tr_ustr = f"{u['trades']}*" if r["thin_unseen"] else f"{u['trades']}"
        L.append(f"| {r['dial']} | {r['window_min']} | {r['dip_pct']:g} | {r['pullback_pct']:.3g} | "
                 f"{r['push_usd']:.2f} | {m['passes']}/45 | {fmt_days(m['median_days'])} | "
                 f"{fmt_money(m['net_usd'])} | {m['trades']} | {thin} | "
                 f"{fmt_money(m['worst_balance'])} | {m['floor_touches']} | "
                 f"{fmt_money(u['net_usd'])} | {tr_ustr} | {fmt_money(u['worst_balance'])} | "
                 f"{u['passes']}/8 / {u['floor_touches']} | {'YES' if r['qualifies'] else 'NO'} |")
    L.append("")
    L.append("## 2. Best two changes together")
    L.append("")
    if combo_rec is not None:
        m = combo_rec["main"]; u = combo_rec["unseen"]
        ch = " + ".join(
            f"{r['dial_group']}={r[r['dial_group']]}" for r in chosen_changes)
        L.append(f"- Combined changes: **{ch}** -> window {combo_rec['window']}m, dip {combo_rec['dip']*100:g}%, pullback {combo_rec['pullback']*100:.3f}%, push ${combo_rec['push']:.2f}.")
        L.append(f"- Result: {m['passes']}/45 passes, median {fmt_days(m['median_days'])} days, net {fmt_money(m['net_usd'])} on {m['trades']} trades, worst balance {fmt_money(m['worst_balance'])}, {m['floor_touches']} floor touches. Unseen: {fmt_money(u['net_usd'])} on {u['trades']} trades, worst balance {fmt_money(u['worst_balance'])}, {u['passes']}/8 starts passed, {u['floor_touches']} floor touches; qualifies {combo_rec['qualifies']}.")
    else:
        L.append("- No two qualifying non-baseline changes to combine.")
    L.append("")
    L.append("## 3. Best entry and comparison with current rule")
    L.append("")
    bm2 = baseline_rec["main"]; bu2 = baseline_rec["unseen"]
    best_m = best["main"]; best_u = best["unseen"]
    L.append(f"- **Best entry:** window {best['window']}m, dip {best['dip']*100:g}%, pullback {best['pullback']*100:.3f}%, push ${best['push']:.2f}.")
    L.append(f"- **Plain rule:** {plain_rule(best)}")
    L.append(f"- **Against current (15m, 2.5%, 0.625%, $0.10):** passes {best_m['passes']}/45 vs {bm2['passes']}/45; net {fmt_money(best_m['net_usd'])} vs {fmt_money(bm2['net_usd'])} on {best_m['trades']} vs {bm2['trades']} trades; unseen {fmt_money(best_u['net_usd'])} on {best_u['trades']} vs {fmt_money(bu2['net_usd'])} on {bu2['trades']} trades. Median days {fmt_days(best_m['median_days'])} vs {fmt_days(bm2['median_days'])}; worst balance {fmt_money(best_m['worst_balance'])} vs {fmt_money(bm2['worst_balance'])}; floor touches {best_m['floor_touches']} vs {bm2['floor_touches']}.")
    L.append(f"- **Verdict:** {doc['verdict']}.")
    L.append("")
    L.append("## 4. Controls and limits")
    L.append("")
    for x in controls:
        L.append("- " + x)
    L.append("")
    L.append("Files: `sweep_out/sequence_avaxdip_entry_sweep_rambo.json`, `sequence_avaxdip_entry_sweep_2026_12_23.py`, this report.")
    report = "\n".join(L) + "\n"
    out = M.C.clean(doc)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    OUT_MD.write_text(report, encoding="utf-8")
    print("checks: baseline matches current rule OK", flush=True)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"best: {best['window']}m / {best['dip']*100:g}% / {best['pullback']*100:.3f}% / ${best['push']:.2f} better={better}")
    print(f"elapsed {time.time() - t0:.2f}")


if __name__ == "__main__":
    main()
