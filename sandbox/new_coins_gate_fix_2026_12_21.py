"""Gate-directed retune of the 23 new coins on each coin's best relative.

Rules:
- Failed months: raise goal by 1 percentage point, or widen trail.
- Failed shuffle: raise entry threshold in 0.1 point steps.
- Fewer than 10 test trades: loosen entry threshold in 0.1 point steps.
- One setting changed at a time from the coin's original best relative.
- Same tune/test windows, funded cost 0.04%/side, 20 day-block shuffles.
- Paper only. No live config, rule 71, or live bot file change.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import family_relatives_2026_12_21 as fr  # noqa: E402
import new_coins_relatives_2026_12_21 as nc  # noqa: E402

REPORT_JSON = HERE / "new_coins_relatives_2026_12_21.json"
OUT_JSON = HERE / "new_coins_gate_fix_2026_12_21.json"
OUT_MD = HERE / "new_coins_gate_fix_2026_12_21.md"
LOG_PATH = HERE / "logs" / "new_coins_gate_fix_2026_12_21.log"
N_SHUFFLES = 20
STEP = 0.001  # 0.1 percentage point

ENTRY_META = {
    1: {"key": "dip", "name": "dip", "loose_dir": -1,
        "lo": 0.001, "hi": 0.08},
    2: {"key": "dip", "name": "dip", "loose_dir": -1,
        "lo": 0.001, "hi": 0.08},
    3: {"key": "flat", "name": "flat range", "loose_dir": 1,
        "lo": 0.001, "hi": 0.05},
    5: {"key": "threshold", "name": "hump threshold", "loose_dir": -1,
        "lo": 0.001, "hi": 0.10},
    6: {"key": "spike", "name": "spike threshold", "loose_dir": -1,
        "lo": 0.001, "hi": 0.10},
}
GATE_LABELS = {
    "tune_positive": "tune > 0",
    "test_positive": "test > 0",
    "test_trades_ge_10": "test trades >= 10",
    "months_ok": "positive months >= need",
    "beats_shuffle": "beats shuffle",
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def pct(x):
    if x is None:
        return "none"
    x = float(x) * 100.0
    if abs(x - round(x)) < 1e-7:
        return f"{int(round(x))}%"
    return f"{x:.1f}%"


def pct_step(x):
    return f"{float(x) * 100.0:.1f}%"


def parse_exit(exit_rule):
    mg = re.search(r"goal (\d+(?:\.\d+)?)%", exit_rule or "")
    mt = re.search(r"trail (\d+(?:\.\d+)?)%", exit_rule or "")
    ms = re.search(r"stop (\d+(?:\.\d+)?)%", exit_rule or "")
    return (
        float(mg.group(1)) / 100.0 if mg else None,
        float(mt.group(1)) / 100.0 if mt else None,
        float(ms.group(1)) / 100.0 if ms else None,
    )


def bars_for_chart(bars5, chart):
    if chart == "5m":
        return bars5
    if chart == "15m":
        return fr.resample_bars(bars5, 3)
    if chart == "1h":
        return fr.resample_bars(bars5, 12)
    raise ValueError(chart)


def build_cfg(rel_id, chart, bars, params, override=None):
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    if rel_id == 1:
        d = float(params["dip"] if override is None else override)
        trig = params.get("trigger", "hl")
        trend = OK & (C > fr.shift_arr(C, 12)) & fr.ok_win(OK, 12, 0.8)
        hh_prev = fr.shift_arr(fr.roll_max(H, 12), 1)
        plow = fr.roll_min(L, 4) * 0.999
        dip = OK & np.isfinite(hh_prev) & (hh_prev > 0) & (
            L <= hh_prev * (1.0 - d))
        recent = fr.shift_arr(fr.roll_max(dip.astype(float), 3), 1) > 0
        tr = (L > fr.shift_arr(L, 1)) if trig == "hl" else (C > O)
        sig = trend & recent & tr & OK
        tlab = "first higher low" if trig == "hl" else "first green 5m close"
        label = f"dip off 1h high {pct(d)}; {tlab}; stop under pullback low"
        return {"label": label, "sig": sig, "stop_at_sig": plow,
                "params": {"dip": round(d, 6), "trigger": trig, "bar": "5m"}}
    if rel_id == 2:
        d = float(params["dip"] if override is None else override)
        trend_name = params.get("trend", "1d up")
        trig = params.get("trigger", "hl")
        hour_bars = 4 if chart == "15m" else 1
        if trend_name == "4h up":
            lb = 16 if chart == "15m" else 4
        else:
            trend_name = "1d up"
            lb = 96 if chart == "15m" else 24
        trend = OK & (C > fr.shift_arr(C, lb)) & fr.ok_win(OK, lb, 0.8)
        hh_prev = fr.shift_arr(fr.roll_max(H, hour_bars), 1)
        plow = fr.roll_min(L, 3) * 0.999
        dip = OK & np.isfinite(hh_prev) & (hh_prev > 0) & (
            L <= hh_prev * (1.0 - d))
        recent = fr.shift_arr(fr.roll_max(dip.astype(float), 2), 1) > 0
        tr = (L > fr.shift_arr(L, 1)) if trig == "hl" else (C > O)
        sig = trend & recent & tr & OK
        tlab = "first higher low" if trig == "hl" else "first green close"
        label = (f"{chart} {trend_name}; dip off prior hour high {pct(d)}; "
                 f"{tlab}; stop under pullback low")
        return {"label": label, "sig": sig, "stop_at_sig": plow,
                "params": {"trend": trend_name, "dip": round(d, 6),
                           "trigger": trig, "bar": chart}}
    if rel_id == 3:
        r = float(params["flat"] if override is None else override)
        W = int(params.get("window_min", 30)) // 5
        day = OK & (C > fr.shift_arr(C, 288)) & fr.ok_win(OK, 288, 0.8)
        hmax = fr.shift_arr(fr.roll_max(H, W), 1)
        lmin = fr.shift_arr(fr.roll_min(L, W), 1)
        ok = fr.ok_win(OK, W, 0.8)
        flat = (ok & np.isfinite(hmax) & np.isfinite(lmin) & (lmin > 0)
                & ((hmax - lmin) / lmin <= r))
        sig = day & flat & OK & (C > hmax)
        wlab = f"{int(params.get('window_min', 30))}m"
        label = (f"positive 24h; flat {pct(r)} for {wlab}; first close above "
                 f"range high; stop under range low")
        return {"label": label, "sig": sig, "stop_at_sig": lmin * 0.999,
                "params": {"flat": round(r, 6),
                           "window_min": int(params.get("window_min", 30)),
                           "bar": "5m"}}
    if rel_id == 4:
        trend = OK & (C > fr.shift_arr(C, 12)) & fr.ok_win(OK, 12, 0.8)
        l1 = fr.shift_arr(L, 1)
        l2 = fr.shift_arr(L, 2)
        higher = OK & (L > l1) & (l1 > l2)
        sig = trend & higher
        stop = fr.roll_min(L, 3) * 0.999
        label = ("1h up trend; three rising 5m lows; buy third higher low; "
                 "stop under ladder low")
        return {"label": label, "sig": sig, "stop_at_sig": stop,
                "params": {"bar": "5m", "lows": 3}}
    if rel_id == 5:
        th = float(params["threshold"] if override is None else override)
        base_low = fr.shift_arr(fr.roll_min(L, 3), 2)
        c2 = fr.shift_arr(C, 2)
        h2 = fr.shift_arr(H, 2)
        l1 = fr.shift_arr(L, 1)
        dip_low = l1 * 0.999
        ok = OK & fr.ok_win(OK, 5, 0.8)
        first_rise = np.isfinite(base_low) & (base_low > 0) & (
            c2 >= base_low * (1.0 + th))
        dip = np.isfinite(h2) & (h2 > 0) & (l1 <= h2 * (1.0 - th))
        hold = np.isfinite(base_low) & (l1 > base_low)
        second_rise = np.isfinite(l1) & (l1 > 0) & (
            C >= l1 * (1.0 + th)) & (C > c2)
        sig = ok & first_rise & dip & hold & second_rise
        label = f"{chart} rise-dip-rise hump {pct(th)}; stop under dip low"
        return {"label": label, "sig": sig, "stop_at_sig": dip_low,
                "params": {"threshold": round(th, 6), "bar": chart}}
    if rel_id == 6:
        sp = float(params["spike"] if override is None else override)
        pb = float(params.get("pullback", 0.008))
        prev_c = fr.shift_arr(C, 1)
        W = 6 if chart == "5m" else 10
        plow = fr.roll_min(L, 2) * 0.999
        spike = OK & np.isfinite(prev_c) & (prev_c > 0) & (
            H >= prev_c * (1.0 + sp))
        sv = np.where(spike, H, 0.0)
        recent_high = fr.shift_arr(fr.roll_max(sv, W), 1)
        pull = OK & np.isfinite(recent_high) & (recent_high > 0) & (
            L <= recent_high * (1.0 - pb))
        label = (f"{chart} spike up {pct(sp)}; buy pullback {pct_step(pb)}; "
                 f"stop under pullback low")
        return {"label": label, "sig": pull, "stop_at_sig": plow,
                "params": {"spike": round(sp, 6), "pullback": pb, "bar": chart}}
    if rel_id == 7:
        prev_c = fr.shift_arr(C, 1)
        trend = OK & np.isfinite(prev_c) & (C > prev_c)
        pull = np.isfinite(prev_c) & (L < prev_c)
        sig = trend & pull
        label = ("1h up bar with low below prior close (any pullback); wide "
                 "stop; no small goal")
        return {"label": label, "sig": sig, "stop_at_sig": None,
                "params": {"bar": "1h"}}
    raise ValueError(rel_id)


def exit_label(rel_id, goal, trail, stop_pct):
    if rel_id in (1, 2):
        tail = "stop pullback low"
    elif rel_id == 3:
        tail = "stop range low"
    elif rel_id == 4:
        tail = "stop ladder low"
    elif rel_id == 5:
        tail = "stop dip low"
    elif rel_id == 6:
        tail = "stop pullback low"
    else:
        tail = None
    if rel_id == 6:
        lab = f"next push goal {pct(goal)}; {tail}"
        return lab
    if rel_id == 7:
        return f"stop {pct(stop_pct)}; trail {pct(trail)}; hold 24h; no goal"
    parts = [f"goal {pct(goal)}"]
    if trail is not None:
        parts.append(f"trail {pct_step(trail)}")
    else:
        parts.append("no trail")
    parts.append(tail)
    return "; ".join(parts)


def _make_result(rel_id, chart, cfg, exit_rule, horizon, tune_vals,
                 test_vals, months_avail, need_months, bars, sig_t_idx,
                 sig_e_idx, all_vals):
    if len(tune_vals) == 0:
        tune = {"n": 0, "wins": 0, "win_rate": None, "net": 0.0}
    else:
        tune = {
            "n": int(len(tune_vals)),
            "wins": int((tune_vals > 0).sum()),
            "win_rate": round(float((tune_vals > 0).mean()), 4),
            "net": round(float(tune_vals.sum() * fr.STAKE), 2),
        }
    if len(test_vals) == 0:
        test = {"n": 0, "wins": 0, "win_rate": None, "net": 0.0}
    else:
        test = {
            "n": int(len(test_vals)),
            "wins": int((test_vals > 0).sum()),
            "win_rate": round(float((test_vals > 0).mean()), 4),
            "net": round(float(test_vals.sum() * fr.STAKE), 2),
        }
    all_idx = np.r_[sig_t_idx, sig_e_idx]
    monthly, pos_months = fr._monthly_for(
        bars, all_idx, all_vals > 0, all_vals, months_avail)
    return {
        "relative": rel_id, "chart": chart,
        "setting": f"{cfg['label']}; {exit_rule['label']}",
        "params": dict(cfg["params"]),
        "exit_rule": exit_rule["label"],
        "horizon_bars": horizon,
        "tune": tune, "test": test,
        "months_total": len(months_avail),
        "need_months": need_months,
        "monthly": monthly,
        "positive_months": pos_months,
        "positive_months_count": len(pos_months),
    }


def evaluate_custom(bars5, rel_id, chart, params, goal, trail, stop_pct,
                    horizon, override=None):
    bars = bars_for_chart(bars5, chart)
    cfg = build_cfg(rel_id, chart, bars, params, override=override)
    custom_stop = rel_id != 7
    spacing = horizon + 1
    n = len(bars["C"])
    TB = fr.tune_bars_of(bars)
    last_tune = TB - 1 - horizon
    last_test = n - 1 - horizon
    if last_tune < 0 or last_test <= TB:
        return None
    sig = cfg["sig"] & bars["OK"]
    idx_t = fr.spaced_signals(sig, spacing, 0, last_tune)
    idx_e = fr.spaced_signals(sig, spacing, TB, last_test)
    e_t = idx_t + 1
    good_t = ((e_t < n) & bars["OK"][np.clip(e_t, 0, n - 1)]
              & (bars["O"][np.clip(e_t, 0, n - 1)] > 0))
    idx_t = idx_t[good_t]
    e_e = idx_e + 1
    good_e = ((e_e < n) & bars["OK"][np.clip(e_e, 0, n - 1)]
              & (bars["O"][np.clip(e_e, 0, n - 1)] > 0))
    idx_e = idx_e[good_e]
    if len(idx_t) == 0 and len(idx_e) == 0:
        return None
    sig_idx = np.r_[idx_t, idx_e]
    stop_arr = None
    if custom_stop:
        stop_arr = np.asarray(cfg["stop_at_sig"], dtype=float)[sig_idx]
    ex = {"goal": goal, "trail": trail, "stop": stop_pct,
          "label": exit_label(rel_id, goal, trail, stop_pct)}
    net_f, net_s = fr.simulate_outcomes(bars, sig_idx, stop_arr, [ex],
                                        horizon, custom_stop)
    nt = len(idx_t)
    vf = net_f[0]
    vs = net_s[0]
    months_avail = fr.available_months(bars)
    need_months = max(1, int(math.ceil(len(months_avail) * 4.0 / 7.0)))
    out = {}
    out["funded"] = _make_result(
        rel_id, chart, cfg, ex, horizon,
        vf[:nt], vf[nt:], months_avail, need_months, bars,
        idx_t, idx_e, vf)
    out["spot"] = _make_result(
        rel_id, chart, cfg, ex, horizon,
        vs[:nt], vs[nt:], months_avail, need_months, bars,
        idx_t, idx_e, vs)
    out["funded"]["shuffle"] = None
    out["funded"]["repeat"] = False
    return out


def gates_of(res):
    f = res["funded"] if "funded" in res and "test" not in res else res
    sh_max = None
    if f.get("shuffle"):
        sh_max = f["shuffle"]["max_test_net"]
    return {
        "tune_positive": bool(f["tune"]["net"] > 0),
        "test_positive": bool(f["test"]["net"] > 0),
        "test_trades_ge_10": bool(f["test"]["n"] >= fr.MIN_TEST_TRADES),
        "months_ok": bool(f.get("positive_months_count", 0)
                          >= f.get("need_months", 1)),
        "beats_shuffle": bool(sh_max is not None
                              and f["test"]["net"] > sh_max),
    }


def gates_known(res):
    """Four gates that do not need a new shuffle control."""
    g = gates_of(res)
    return g


def gate_count_known(g):
    return sum(int(g[k]) for k in ("tune_positive", "test_positive",
                                    "test_trades_ge_10", "months_ok"))


def run_shuffle_funded(coin, coin_idx, rel_id, chart, params, goal, trail,
                       stop_pct, horizon, override=None):
    bars5 = nc.load_bars_db(coin, "5m")
    nets = []
    for rep in range(N_SHUFFLES):
        rng = np.random.default_rng(20261221 + 100003 * coin_idx
                                    + 1009 * rel_id + 97 * rep)
        sb5 = fr.shuffle_bars(bars5, rng, 288)
        r = evaluate_custom(sb5, rel_id, chart, params, goal, trail,
                            stop_pct, horizon, override=override)
        if r is None:
            nets.append(0.0)
        else:
            nets.append(float(r["funded"]["test"]["net"]))
    return nets


def attach_shuffle(coin_idx, coin, version, rel_id, chart, params, goal,
                   trail, stop_pct, horizon, override=None):
    nets = run_shuffle_funded(coin, coin_idx, rel_id, chart, params, goal,
                              trail, stop_pct, horizon, override=override)
    sh_max = max(nets) if nets else 0.0
    sh_med = float(np.median(nets)) if nets else 0.0
    f = version["funded"]
    f["shuffle"] = {
        "runs": len(nets),
        "test_nets": [round(float(x), 2) for x in nets],
        "max_test_net": round(float(sh_max), 2),
        "median_test_net": round(float(sh_med), 2),
        "beats_shuffle": bool(nets and f["test"]["net"] > sh_max),
    }
    f["repeat"] = bool(
        f["tune"]["net"] > 0.0
        and f["test"]["net"] > 0.0
        and f["test"]["n"] >= fr.MIN_TEST_TRADES
        and f.get("positive_months_count", 0) >= f["need_months"]
        and bool(nets and f["test"]["net"] > sh_max)
    )
    return version


def compact_version(version, source, change):
    f = version["funded"]
    g = gates_of(f)
    return {
        "source": source,
        "change": change,
        "setting": f.get("setting"),
        "params": f.get("params"),
        "exit_rule": f.get("exit_rule"),
        "chart": f.get("chart"),
        "horizon_bars": f.get("horizon_bars"),
        "tune": f.get("tune"),
        "test": f.get("test"),
        "months_total": f.get("months_total"),
        "need_months": f.get("need_months"),
        "positive_months_count": f.get("positive_months_count"),
        "shuffle_max": (f.get("shuffle") or {}).get("max_test_net"),
        "repeat": bool(f.get("repeat")),
        "gates": g,
        "gates_passed": [GATE_LABELS[k] for k in g if g[k]],
        "gates_failed": [GATE_LABELS[k] for k in g if not g[k]],
    }


def tune_coin(coin, coin_idx, base):
    t0 = time.time()
    bars5 = nc.load_bars_db(coin, "5m")
    rel_id = int(base["relative"])
    chart = base["chart"]
    horizon = int(base["horizon_bars"])
    params = dict(base["params"])
    goal, trail, stop_pct = parse_exit(base.get("exit_rule", ""))
    if rel_id != 7:
        stop_pct = None
    base_gates = gates_of(base)
    base_pass = all(base_gates.values())
    base_version = {
        "funded": copy.deepcopy(base),
        "spot": None,
    }
    chosen = base_version
    chosen_meta = {"source": "base", "change": "kept original best relative"}
    versions = [chosen]
    meta_by_id = {id(chosen): chosen_meta}
    tried = []
    base_match = None
    mismatches = []

    # Verify the custom single-config evaluator against the original base.
    chk = evaluate_custom(bars5, rel_id, chart, params, goal, trail,
                          stop_pct, horizon)
    if chk is not None:
        cf = chk["funded"]
        base_match = bool(
            cf["tune"]["n"] == base["tune"]["n"]
            and cf["test"]["n"] == base["test"]["n"]
            and abs(cf["tune"]["net"] - base["tune"]["net"]) < 0.02
            and abs(cf["test"]["net"] - base["test"]["net"]) < 0.02
            and cf.get("positive_months_count")
            == base.get("positive_months_count")
        )
        if not base_match:
            mismatches.append({
                "custom": {k: cf.get(k) for k in
                           ("tune", "test", "positive_months_count")},
                "base": {k: base.get(k) for k in
                         ("tune", "test", "positive_months_count")},
            })
    if base_pass:
        out = make_coin_output(coin, base, chosen, chosen_meta,
                               base_gates, base_pass, tried, base_match,
                               mismatches, time.time() - t0)
        return out

    # 1) Entry-threshold candidates for trade-count / shuffle gates.
    em = ENTRY_META.get(rel_id)
    if em is not None:
        key = em["key"]
        base_val = float(params.get(key, 0.01))
        loosen_dir = int(em["loose_dir"])
        need_more_trades = not base_gates["test_trades_ge_10"]
        need_tighten = (not base_gates["beats_shuffle"]
                        or not base_gates["test_positive"]
                        or not base_gates["tune_positive"])
        need_loosen = need_more_trades or not base_gates["test_positive"]
        dirs = []
        if need_loosen:
            dirs.append((loosen_dir, "loosen"))
        if need_tighten:
            dirs.append((-loosen_dir, "tighten"))
        # If only shuffle failed, tighten; if only trades failed, loosen.
        seen_vals = {round(base_val, 6)}
        real_entry = []
        for direction, dname in dirs:
            val = base_val
            streak = 0
            for step_i in range(1, 36):
                val = round(val + direction * STEP, 6)
                if val < em["lo"] - 1e-9 or val > em["hi"] + 1e-9:
                    break
                if round(val, 6) in seen_vals:
                    continue
                seen_vals.add(round(val, 6))
                r = evaluate_custom(bars5, rel_id, chart, params, goal,
                                    trail, stop_pct, horizon, override=val)
                if r is None:
                    continue
                f = r["funded"]
                g = gates_of(f)
                real_entry.append({
                    "override": val, "direction": dname, "res": r,
                    "g": g, "known": gate_count_known(g),
                    "test_net": f["test"]["net"], "test_n": f["test"]["n"],
                    "tune_net": f["tune"]["net"],
                })
                # Stop once a run of steps satisfies the targeted direction.
                if dname == "loosen":
                    if f["test"]["n"] >= fr.MIN_TEST_TRADES:
                        streak += 1
                    else:
                        streak = 0
                else:
                    if (f["test"]["net"] > base["shuffle"]["max_test_net"]
                            and known_gate_count(f) >= 3):
                        streak += 1
                    else:
                        streak = 0
                if streak >= 3:
                    break
        if real_entry:
            # Keep up to two best per direction and up to four total.
            picks = []
            for dname in ("loosen", "tighten"):
                cand = [x for x in real_entry if x["direction"] == dname]
                cand.sort(key=lambda x: (x["known"], x["test_n"] >= 10,
                                         x["test_net"]), reverse=True)
                picks.extend(cand[:2])
            seen_pick = set()
            picks = [p for p in picks
                     if not (p["override"] in seen_pick
                             or seen_pick.add(p["override"]))]
            for p in picks[:4]:
                ver = attach_shuffle(
                    coin_idx, coin, p["res"], rel_id, chart, params, goal,
                    trail, stop_pct, horizon, override=p["override"])
                f = ver["funded"]
                change = (f"{em['name']} {pct_step(base_val)} -> "
                          f"{pct_step(p['override'])} ({p['direction']})")
                versions.append(ver)
                meta_by_id[id(ver)] = {"source": "entry_threshold",
                                       "change": change}
                tried.append(compact_version(ver, "entry_threshold", change))

    # 2) Exit candidates when the months gate fails.
    if not base_gates["months_ok"]:
        exit_cands = []
        if goal is not None:
            exit_cands.append(("goal", goal + 0.01, trail,
                               f"goal {pct(goal)} -> {pct(goal + 0.01)}"))
        if trail is not None:
            for add, lab in ((0.005, "0.5 points"), (0.01, "1 point")):
                exit_cands.append((
                    "trail", goal, trail + add,
                    f"trail {pct_step(trail)} -> {pct_step(trail + add)}"))
        for setting_key, g2, t2, change in exit_cands:
            r = evaluate_custom(bars5, rel_id, chart, params, g2, t2,
                                stop_pct, horizon)
            if r is None:
                continue
            ver = attach_shuffle(coin_idx, coin, r, rel_id, chart, params,
                                 g2, t2, stop_pct, horizon)
            versions.append(ver)
            meta_by_id[id(ver)] = {"source": f"exit_{setting_key}",
                                   "change": change}
            tried.append(compact_version(ver, f"exit_{setting_key}", change))

    # Keep the best version: repeat first, then gates passed, then test net.
    def rank(ver):
        f = ver["funded"]
        g = gates_of(f)
        return (int(bool(f.get("repeat"))), sum(int(v) for v in g.values()),
                float(f["test"]["net"]), float(f["tune"]["net"]))

    chosen = max(versions, key=rank)
    chosen_meta = meta_by_id[id(chosen)]
    out = make_coin_output(coin, base, chosen, chosen_meta,
                           base_gates, base_pass, tried, base_match,
                           mismatches, time.time() - t0)
    return out


def known_gate_count(f):
    g = gates_of(f)
    return gate_count_known(g)


def make_coin_output(coin, base, chosen, chosen_meta, base_gates, base_pass,
                     tried, base_match, mismatches, seconds):
    cf = chosen["funded"]
    cg = gates_of(cf)
    base_comp = compact_version({"funded": base}, "base",
                                "original best funded relative")
    chosen_comp = compact_version(chosen, chosen_meta["source"],
                                  chosen_meta["change"])
    chosen_comp["monthly"] = cf.get("monthly")
    chosen_comp["positive_months"] = cf.get("positive_months")
    chosen_comp["shuffle"] = cf.get("shuffle")
    chosen_comp["tune"] = cf.get("tune")
    chosen_comp["test"] = cf.get("test")
    return {
        "coin": coin,
        "relative": int(base["relative"]),
        "base": base_comp,
        "chosen": chosen_comp,
        "base_gates": base_gates,
        "base_gates_failed": [GATE_LABELS[k] for k in base_gates
                              if not base_gates[k]],
        "chosen_gates": cg,
        "chosen_gates_passed": [GATE_LABELS[k] for k in cg if cg[k]],
        "chosen_gates_failed": [GATE_LABELS[k] for k in cg if not cg[k]],
        "chosen_repeat": bool(cf.get("repeat")),
        "base_repeat": bool(base.get("repeat")),
        "changed": chosen_meta["source"] != "base",
        "change": chosen_meta["change"],
        "tried_count": len(tried),
        "tried": tried,
        "base_match_custom_eval": base_match,
        "custom_eval_mismatches": mismatches,
        "seconds": round(seconds, 1),
    }


def select_base_coins(report):
    bases = {}
    for coin in report["tested_coins"]:
        rels = report["coins"][coin]["relatives"]
        rows = []
        for r in ("1", "2", "3", "4", "5", "6", "7"):
            rr = rels.get(r)
            if isinstance(rr, dict) and rr.get("funded"):
                rows.append((rr["funded"], int(r)))
        if not rows:
            continue
        # Best funded test net; tie break by tune net then relative id.
        f, rid = max(rows, key=lambda x: (
            float(x[0]["test"]["net"]), float(x[0]["tune"]["net"]), -x[1]))
        f = copy.deepcopy(f)
        f["relative"] = rid
        if "shuffle" not in f:
            f["shuffle"] = {"max_test_net": 0.0, "beats_shuffle": False,
                            "runs": 0, "test_nets": []}
        if "repeat" not in f:
            f["repeat"] = bool(
                f["tune"]["net"] > 0 and f["test"]["net"] > 0
                and f["test"]["n"] >= fr.MIN_TEST_TRADES
                and f.get("positive_months_count", 0) >= f["need_months"]
                and f["test"]["net"] > f["shuffle"]["max_test_net"])
        bases[coin] = f
    return bases


def write_reports(results, bases):
    coins = sorted(results, key=lambda c: nc.COINS.index(c)
                   if c in nc.COINS else 999)
    doc = {
        "run_at": now_iso(),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "funded",
        "fee_per_side_pct": 0.04,
        "tune_window": "2026-01-01..2026-06-30",
        "test_window": "2026-07-01..2026-12-16",
        "n_shuffles": N_SHUFFLES,
        "rules": {
            "months_fail": "raise goal by 1 point or widen trail",
            "shuffle_fail": "raise entry threshold by 0.1 point steps",
            "trades_lt_10": "loosen entry by 0.1 point steps",
        },
        "coin_count": len(coins),
        "chosen_repeats": [c for c in coins if results[c]["chosen_repeat"]],
        "coins": {c: results[c] for c in coins},
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    lines = []
    lines.append("# Gate-directed retune — 23 new coins — paper only")
    lines.append("")
    lines.append(f"Run: {doc['run_at']}. Paper only. No live config change. "
                 "sent:false, phone_push:false, paper_only:true.")
    lines.append("")
    lines.append("Each coin uses its original best funded relative. One "
                 "setting changes at a time. Same tune/test windows, funded "
                 "cost 0.04% per side, and 20 day-block shuffles.")
    lines.append("")
    lines.append("Rules used: months fail -> raise goal by 1 point or widen "
                 "trail; shuffle fail -> raise entry threshold by 0.1 point "
                 "steps; fewer than 10 test trades -> loosen entry in 0.1 "
                 "point steps. Best version kept by repeat, then gates "
                 "passed, then funded test net.")
    lines.append("")
    lines.append("## Chosen version — one line per coin")
    lines.append("")
    for c in coins:
        x = results[c]
        ch = x["chosen"]
        passed = ", ".join(x["chosen_gates_passed"]) or "none"
        failed = ", ".join(x["chosen_gates_failed"]) or "none"
        lines.append(
            f"- **{c}** — R{x['relative']} | {ch['setting']} | "
            f"test {ch['test']['n']} trades, {fr.fmt_money(ch['test']['net'])}; "
            f"tune {fr.fmt_money(ch['tune']['net'])} | "
            f"change: {x['change']} | pass: {passed} | fail: {failed}"
        )
    lines.append("")
    lines.append("## Table — 23 coins, chosen version, gates")
    lines.append("")
    lines.append("| Coin | Best rel | Chosen change | Chosen setting | "
                 "Test trades / net | Tune net | Shuffle max | Pass | Still fail |")
    lines.append("|---|---:|---|---|---:|---:|---:|---|---|")
    for c in coins:
        x = results[c]
        ch = x["chosen"]
        lines.append(
            f"| {c} | R{x['relative']} | {x['change']} | {ch['setting']} | "
            f"{ch['test']['n']} / {fr.fmt_money(ch['test']['net'])} | "
            f"{fr.fmt_money(ch['tune']['net'])} | "
            f"{fr.fmt_money(ch['shuffle_max'])} | "
            f"{', '.join(x['chosen_gates_passed']) or 'none'} | "
            f"{', '.join(x['chosen_gates_failed']) or 'none'} |"
        )
    lines.append("")
    lines.append("## Base gate failures before retune")
    lines.append("")
    for c in coins:
        x = results[c]
        base = x["base"]
        lines.append(
            f"- {c} R{x['relative']}: test {base['test']['n']} trades, "
            f"{fr.fmt_money(base['test']['net'])}; failed: "
            f"{', '.join(x['base_gates_failed']) or 'none'}."
        )
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- Gate checks use funded cost only. No live config, rule 71, "
                 "or live bot file changed.")
    lines.append("- LDOUSD R5 was already a repeat; it keeps its original "
                 "version and is the sixth paper book.")
    lines.append(f"- Custom evaluator matched original base results for "
                 f"{sum(1 for c in coins if results[c]['base_match_custom_eval'])} "
                 f"of {len(coins)} coins.")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def selfcheck(report, coins):
    bases = select_base_coins(report)
    for c in coins:
        base = bases[c]
        bars5 = nc.load_bars_db(c, "5m")
        rel_id = int(base["relative"])
        goal, trail, stop_pct = parse_exit(base.get("exit_rule", ""))
        if rel_id != 7:
            stop_pct = None
        r = evaluate_custom(bars5, rel_id, base["chart"], base["params"],
                            goal, trail, stop_pct, base["horizon_bars"])
        cf = r["funded"]
        print(c, "R", rel_id, base["chart"])
        print("  base  ", base["tune"], base["test"],
              base.get("positive_months_count"))
        print("  custom", cf["tune"], cf["test"], cf.get("positive_months_count"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()
    report = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    bases = select_base_coins(report)
    if args.selfcheck:
        selfcheck(report, ["LDOUSD", "CRVUSD", "DOTUSD", "GRASSUSD",
                           "FILUSD", "SUSD"])
        return
    t0 = time.time()
    log(f"start gate fix coins={len(bases)}")
    results = {}
    with ProcessPoolExecutor(max_workers=5) as ex:
        futs = {}
        for i, c in enumerate(nc.COINS):
            if c not in bases:
                continue
            futs[ex.submit(tune_coin, c, i, bases[c])] = c
        for fut in as_completed(futs):
            c = futs[fut]
            try:
                r = fut.result()
            except Exception as exc:
                log(f"ERROR {c}: {type(exc).__name__}: {exc}")
                raise
            results[c] = r
            ch = r["chosen"]
            log(f"{c} R{r['relative']} chosen={r['change']} test_n={ch['test']['n']} "
                f"test_net={ch['test']['net']} tune={ch['tune']['net']} "
                f"repeat={r['chosen_repeat']} fail={r['chosen_gates_failed']} "
                f"tried={r['tried_count']} base_match={r['base_match_custom_eval']} "
                f"({r['seconds']}s)")
            write_reports(results, bases)
    write_reports(results, bases)
    log(f"done {time.time()-t0:.1f}s coins={len(results)} "
        f"repeats={[c for c in nc.COINS if results.get(c, {}).get('chosen_repeat')]}")
    print(json.dumps({
        "coins": len(results),
        "repeats": [c for c in nc.COINS
                    if results.get(c, {}).get("chosen_repeat")],
    }, indent=1))


if __name__ == "__main__":
    main()
