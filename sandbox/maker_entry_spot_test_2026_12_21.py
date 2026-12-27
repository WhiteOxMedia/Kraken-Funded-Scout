"""Maker-entry and maker-goal-exit spot test on seven family books.

Limit buy is placed at the signal bar's prior close or at the rule's pullback
low. It is live for the next bar only and fills only if that bar trades at or
through the limit (low <= limit). Unfilled = no trade, no fee.

Fees:
- maker entry 0.40% per side
- maker exit at the fixed goal 0.40%
- stop / trail / time exit 0.80% taker
Goal sweep: 2%, 3%, 5%, 8%.
Same tune (Jan 1-Jun 30) and test (Jul 1-Dec 16) windows and 20 day-block
shuffles. Paper only. No live config, rule 71, or live bot file change.
"""
from __future__ import annotations

import json
import math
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
import new_coins_gate_fix_2026_12_21 as gf  # noqa: E402

OUT_JSON = HERE / "maker_entry_spot_test_2026_12_21.json"
OUT_MD = HERE / "maker_entry_spot_test_2026_12_21.md"
LOG_PATH = HERE / "logs" / "maker_entry_spot_test_2026_12_21.log"

MAKER = 0.0040
TAKER = 0.0080
STOP_TAKER = 0.0080
GOALS = [0.02, 0.03, 0.05, 0.08]
VARIANTS = ["prior_close", "pullback_low"]
N_SHUFFLES = 20
COIN_ORDER = ["ETHUSD", "SOLUSD", "UNIUSD", "SUIUSD", "ONDOUSD",
              "LDOUSD", "WIFUSD"]

RULES = {
    "ETHUSD": {
        "book": "family_rel2_ethusd", "relative": 2, "chart": "1h",
        "params": {"trend": "1d up", "dip": 0.009, "trigger": "hl", "bar": "1h"},
        "trail": 0.02, "horizon": 24, "tape": "existing",
    },
    "SOLUSD": {
        "book": "family_rel2_solusd", "relative": 2, "chart": "1h",
        "params": {"trend": "1d up", "dip": 0.01, "trigger": "hl", "bar": "1h"},
        "trail": 0.02, "horizon": 24, "tape": "existing",
    },
    "UNIUSD": {
        "book": "family_rel5_uniusd", "relative": 5, "chart": "1h",
        "params": {"threshold": 0.009, "bar": "1h"},
        "trail": 0.005, "horizon": 12, "tape": "existing",
    },
    "SUIUSD": {
        "book": "family_rel5_suiusd", "relative": 5, "chart": "1h",
        "params": {"threshold": 0.02, "bar": "1h"},
        "trail": 0.005, "horizon": 12, "tape": "existing",
    },
    "ONDOUSD": {
        "book": "family_rel6_ondousd", "relative": 6, "chart": "5m",
        "params": {"spike": 0.02, "pullback": 0.008, "bar": "5m"},
        "trail": None, "horizon": 12, "tape": "existing",
    },
    "LDOUSD": {
        "book": "family_rel5_ldousd", "relative": 5, "chart": "1h",
        "params": {"threshold": 0.02, "bar": "1h"},
        "trail": 0.01, "horizon": 12, "tape": "new",
    },
    "WIFUSD": {
        "book": "family_rel5_wifusd", "relative": 5, "chart": "1h",
        "params": {"threshold": 0.023, "bar": "1h"},
        "trail": 0.02, "horizon": 12, "tape": "new",
    },
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_bars5(rule):
    if rule["tape"] == "new":
        return nc.load_bars_db(rule["coin"], "5m") if "coin" in rule else None
    return fr.load_coin_data(rule["coin"])["5m"]


def load_bars_for_coin(coin):
    rule = dict(RULES[coin], coin=coin)
    return load_bars5(rule)


def prepare(coin, bars5):
    rule = RULES[coin]
    rel = int(rule["relative"])
    chart = rule["chart"]
    bars = gf.bars_for_chart(bars5, chart)
    cfg = gf.build_cfg(rel, chart, bars, rule["params"])
    sig = cfg["sig"] & bars["OK"]
    stop_sig = None
    if cfg.get("stop_at_sig") is not None:
        stop_sig = np.asarray(cfg["stop_at_sig"], dtype=float)
    L = bars["L"]
    C = bars["C"]
    if rel == 2:
        pullback_low = fr.roll_min(L, 3)
    elif rel == 5:
        pullback_low = fr.shift_arr(L, 1)
    elif rel == 6:
        pullback_low = fr.roll_min(L, 2)
    else:
        pullback_low = C.copy()
    months_avail = fr.available_months(bars)
    need_months = max(1, int(math.ceil(len(months_avail) * 4.0 / 7.0)))
    return {
        "coin": coin, "rule": rule, "rel": rel, "chart": chart,
        "bars": bars, "sig": sig, "stop_sig": stop_sig,
        "pullback_low": pullback_low, "limit_prior_close": C,
        "n": len(C), "TB": fr.tune_bars_of(bars),
        "months_avail": months_avail, "need_months": need_months,
        "cfg_label": cfg["label"],
    }


def evaluate_prep(prep, variant, goal, horizon, trail, full=True):
    bars = prep["bars"]
    O, H, L, C, OK = (bars["O"], bars["H"], bars["L"], bars["C"],
                      bars["OK"])
    n = prep["n"]
    TB = prep["TB"]
    sig = prep["sig"]
    spacing = horizon + 1
    last_tune = TB - 2 - horizon
    last_test = n - 2 - horizon
    if last_tune < 0 or last_test <= TB:
        return None
    idx_t = fr.spaced_signals(sig, spacing, 0, last_tune)
    idx_e = fr.spaced_signals(sig, spacing, TB, last_test)
    nt_pot = len(idx_t)
    ne_pot = len(idx_e)
    slots = np.r_[idx_t, idx_e]
    if len(slots) == 0:
        return None
    e = slots + 1
    inb = e < n
    ok_e = np.zeros(len(slots), dtype=bool)
    ok_e[inb] = OK[e[inb]]
    ec = np.clip(e, 0, n - 1)
    open_e = O[ec]
    lim_sig = prep["pullback_low"] if variant == "pullback_low" else \
        prep["limit_prior_close"]
    lim = lim_sig[slots]
    valid = (inb & ok_e & np.isfinite(lim) & (lim > 0)
             & np.isfinite(open_e) & (open_e > 0))
    fill = valid & (L[ec] <= lim)
    filled_pos = np.flatnonzero(fill)
    fill_tune_n = int(fill[:nt_pot].sum())
    fill_test_n = int(fill[nt_pot:].sum())

    def zero_stat():
        return {"n": 0, "wins": 0, "win_rate": None, "net": 0.0}

    res = {
        "variant": variant,
        "goal_pct": round(goal * 100.0, 4),
        "trail_pct": None if trail is None else round(trail * 100.0, 4),
        "horizon_bars": horizon,
        "hold_hours": horizon if prep["chart"] == "1h"
        else round(horizon / 12.0, 2),
        "setting": f"{prep['cfg_label']}; goal {goal*100:.0f}%",
        "potential_tune": nt_pot,
        "potential_test": ne_pot,
        "fill_tune": fill_tune_n,
        "fill_test": fill_test_n,
        "unfilled_tune": nt_pot - fill_tune_n,
        "unfilled_test": ne_pot - fill_test_n,
        "fill_rate_tune": (round(fill_tune_n / nt_pot, 4) if nt_pot else 0.0),
        "fill_rate_test": (round(fill_test_n / ne_pot, 4) if ne_pot else 0.0),
        "months_total": len(prep["months_avail"]),
        "need_months": prep["need_months"],
        "positive_months_count": 0,
        "positive_months": [],
        "tune": zero_stat(),
        "test": zero_stat(),
    }
    if len(filled_pos) == 0:
        return res
    sig_f = slots[filled_pos]
    e_f = e[filled_pos]
    fill_px = np.minimum(O[e_f], lim[filled_pos])
    M = len(sig_f)
    if prep["stop_sig"] is not None:
        stop_arr = prep["stop_sig"][sig_f].copy()
    else:
        stop_arr = fill_px * 0.95
    bad = (~np.isfinite(stop_arr)) | (stop_arr <= 0)
    if bad.any():
        stop_arr[bad] = fill_px[bad] * 0.95
    target = fill_px * (1.0 + goal) if goal else None
    high = fill_px.copy()
    done = np.zeros(M, dtype=bool)
    is_goal = np.zeros(M, dtype=bool)
    exit_px = fill_px.copy()
    start = e_f + 1
    for k in range(horizon):
        idx = start + k
        inb_k = idx < n
        if not inb_k.any():
            break
        idxc = np.clip(idx, 0, n - 1)
        okb = inb_k & OK[idxc]
        act = (~done) & okb
        if act.any():
            sh = act & (L[idxc] <= stop_arr)
            if sh.any():
                px = np.where(O[idxc] < stop_arr, O[idxc], stop_arr)
                exit_px[sh] = px[sh]
                done[sh] = True
            if target is not None:
                gh = (~done) & okb & (H[idxc] >= target)
                if gh.any():
                    pxg = np.maximum(O[idxc], target)
                    exit_px[gh] = pxg[gh]
                    is_goal[gh] = True
                    done[gh] = True
            upd = (~done) & okb
            if upd.any():
                high[upd] = np.maximum(high[upd], H[idxc][upd])
                if trail:
                    act_t = upd & (high >= fill_px * (1.0 + trail))
                    if act_t.any():
                        ns = high[act_t] * (1.0 - trail)
                        stop_arr[act_t] = np.maximum(stop_arr[act_t], ns)
    left = ~done
    if left.any():
        last_idx = np.clip(start + horizon - 1, 0, n - 1)
        exit_px[left] = C[last_idx[left]]
        is_goal[left] = False
    fee_exit = np.where(is_goal, MAKER, STOP_TAKER)
    net = ((exit_px * (1.0 - fee_exit))
           / (fill_px * (1.0 + MAKER)) - 1.0)
    nt_f = fill_tune_n
    net_t = net[:nt_f]
    net_e = net[nt_f:]

    def stats(vals):
        if len(vals) == 0:
            return zero_stat()
        return {
            "n": int(len(vals)),
            "wins": int((vals > 0).sum()),
            "win_rate": round(float((vals > 0).mean()), 4),
            "net": round(float(vals.sum() * fr.STAKE), 2),
        }

    res["tune"] = stats(net_t)
    res["test"] = stats(net_e)
    if full:
        monthly, pos_months = fr._monthly_for(
            bars, sig_f, (net > 0), net, prep["months_avail"])
        res["positive_months"] = pos_months
        res["positive_months_count"] = len(pos_months)
        res["monthly"] = monthly
    return res


def run_coin(coin):
    t0 = time.time()
    rule = RULES[coin]
    bars5 = load_bars_for_coin(coin)
    prep_base = prepare(coin, bars5)
    cases = {}
    for variant in VARIANTS:
        for goal in GOALS:
            key = f"{variant}|{goal*100:.0f}"
            r = evaluate_prep(prep_base, variant, goal, rule["horizon"],
                              rule["trail"], full=True)
            cases[key] = r
    # Shuffle control: same 20 day-block shuffles.
    coin_idx = (nc.COINS.index(coin) if coin in nc.COINS
                else COIN_ORDER.index(coin))
    shuffle_nets = {f"{v}|{g*100:.0f}": [] for v in VARIANTS for g in GOALS}
    for rep in range(N_SHUFFLES):
        rng = np.random.default_rng(
            20261221 + 100003 * coin_idx + 1009 * rule["relative"] + 97 * rep)
        sb5 = fr.shuffle_bars(bars5, rng, 288)
        prep_sh = prepare(coin, sb5)
        for variant in VARIANTS:
            for goal in GOALS:
                key = f"{variant}|{goal*100:.0f}"
                r = evaluate_prep(prep_sh, variant, goal, rule["horizon"],
                                  rule["trail"], full=False)
                shuffle_nets[key].append(
                    0.0 if r is None else float(r["test"]["net"]))
    out = {}
    for key, r in cases.items():
        if r is None:
            continue
        sh = shuffle_nets.get(key) or []
        sh_max = max(sh) if sh else 0.0
        r["shuffle"] = {
            "runs": len(sh),
            "test_nets": [round(float(x), 2) for x in sh],
            "max_test_net": round(float(sh_max), 2),
            "median_test_net": round(float(np.median(sh)), 2) if sh else 0.0,
            "beats_shuffle": bool(sh and r["test"]["net"] > sh_max),
        }
        r["repeat"] = bool(
            r["tune"]["net"] > 0 and r["test"]["net"] > 0
            and r["test"]["n"] >= fr.MIN_TEST_TRADES
            and r["positive_months_count"] >= r["need_months"]
            and bool(sh and r["test"]["net"] > sh_max)
        )
        out[key] = r
    return {"coin": coin, "book": rule["book"], "relative": rule["relative"],
            "chart": rule["chart"], "entry_params": rule["params"],
            "trail": rule["trail"], "horizon_bars": rule["horizon"],
            "goal_sweep": GOALS, "variants": VARIANTS,
            "cases": out, "seconds": round(time.time() - t0, 1)}


def write_reports(results):
    doc = {
        "run_at": now_iso(),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "spot_maker_entry",
        "fees": {
            "maker_entry_pct": 0.40,
            "maker_goal_exit_pct": 0.40,
            "taker_stop_trail_time_exit_pct": 0.80,
            "goal_round_trip_pct": 0.80,
            "goal_gross_breakeven_pct": round(
                (1.0 + MAKER) / (1.0 - MAKER) - 1.0, 6) * 100,
        },
        "fill_rule": (
            "Limit placed after signal close for the next bar only. Filled if "
            "next bar low <= limit; fill price = min(next open, limit). "
            "Unfilled = no trade, no fee."
        ),
        "tune_window": "2026-01-01..2026-06-30",
        "test_window": "2026-07-01..2026-12-16",
        "n_shuffles": N_SHUFFLES,
        "rules": {c: results[c] for c in COIN_ORDER if c in results},
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    lines = []
    lines.append("# Maker-entry / maker-goal-exit spot test — seven books")
    lines.append("")
    lines.append(f"Run: {doc['run_at']}. Paper only. No live config change. "
                 "sent:false, phone_push:false, paper_only:true.")
    lines.append("")
    lines.append("Entry unchanged except the order type. Limit buy placed at "
                 "the prior close or the rule's pullback low for the next bar "
                 "only. Filled only if the next bar trades through it (low <= "
                 "limit). Unfilled = no trade, no fee. Fees: 0.40% maker entry, "
                 "0.40% maker goal exit, 0.80% taker stop/trail/time exit. "
                 "Goal round-trip fee is 0.80%; gross breakeven 0.8032%.")
    lines.append("")
    lines.append("All seven books at goals 2%, 3%, 5%, 8% with each book's "
                 "current trail and hold. Same 20 day-block shuffles. Repeat "
                 "gates use filled test trades and unfilled as no trade.")
    lines.append("")
    lines.append("## Full table — 7 coins x 4 goals x 2 limit placements")
    lines.append("")
    lines.append("| Coin | Goal | Limit | Tune net | Test net | Test trades | "
                 "Test unfilled | Test fill | Shuffle max | Repeat |")
    lines.append("|---|---:|---|---:|---:|---:|---:|---:|---:|---|")
    for c in COIN_ORDER:
        if c not in results:
            continue
        x = results[c]
        for goal in GOALS:
            for var in VARIANTS:
                key = f"{var}|{goal*100:.0f}"
                r = x["cases"].get(key)
                if r is None:
                    lines.append(f"| {c} | {goal*100:g}% | {var} | - | - | - | "
                                 f"- | - | - | - |")
                    continue
                lines.append(
                    f"| {c} | {goal*100:g}% | {var} | "
                    f"{fr.fmt_money(r['tune']['net'])} | "
                    f"{fr.fmt_money(r['test']['net'])} | {r['test']['n']} | "
                    f"{r['unfilled_test']} | "
                    f"{r['fill_rate_test']*100:.1f}% | "
                    f"{fr.fmt_money(r['shuffle']['max_test_net'])} | "
                    f"{'yes' if r['repeat'] else 'no'} |")
    lines.append("")
    lines.append("## Unfilled counts both windows")
    lines.append("")
    lines.append("| Coin | Goal | Limit | Tune filled/potential | Tune unfilled | "
                 "Test filled/potential | Test unfilled | Fill rate (tune/test) |")
    lines.append("|---|---:|---|---:|---:|---:|---:|---:|")
    for c in COIN_ORDER:
        if c not in results:
            continue
        x = results[c]
        for goal in GOALS:
            for var in VARIANTS:
                key = f"{var}|{goal*100:.0f}"
                r = x["cases"].get(key)
                if r is None:
                    continue
                lines.append(
                    f"| {c} | {goal*100:g}% | {var} | "
                    f"{r['fill_tune']}/{r['potential_tune']} | "
                    f"{r['unfilled_tune']} | "
                    f"{r['fill_test']}/{r['potential_test']} | "
                    f"{r['unfilled_test']} | "
                    f"{r['fill_rate_tune']*100:.1f}% / "
                    f"{r['fill_rate_test']*100:.1f}% |")
    lines.append("")
    lines.append("## Repeats")
    lines.append("")
    reps = []
    for c in COIN_ORDER:
        if c not in results:
            continue
        for var in VARIANTS:
            for goal in GOALS:
                key = f"{var}|{goal*100:.0f}"
                r = results[c]["cases"].get(key)
                if r and r["repeat"]:
                    reps.append(f"{c} {var} goal {goal*100:g}%")
    lines.append("Repeats: " + (", ".join(reps) if reps else "none"))
    lines.append("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    t0 = time.time()
    log("start maker-entry spot test seven coins")
    results = {}
    with ProcessPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(run_coin, c): c for c in COIN_ORDER}
        for fut in as_completed(futs):
            c = futs[fut]
            r = fut.result()
            results[c] = r
            reps = [k for k, v in r["cases"].items() if v.get("repeat")]
            log(f"{c} done {r['seconds']}s cases={len(r['cases'])} "
                f"repeats={reps}")
            write_reports(results)
    write_reports(results)
    log(f"done {time.time()-t0:.1f}s repeats=" + str([
        f"{c} {k}" for c in COIN_ORDER if c in results
        for k, v in results[c]["cases"].items() if v.get("repeat")]))
    print(json.dumps({c: {
        k: {"test_net": v["test"]["net"], "test_n": v["test"]["n"],
            "unfilled_test": v["unfilled_test"],
            "fill_rate_test": v["fill_rate_test"],
            "tune_net": v["tune"]["net"],
            "shuffle_max": v["shuffle"]["max_test_net"],
            "repeat": v["repeat"]}
        for k, v in results[c]["cases"].items()
    } for c in COIN_ORDER if c in results}, indent=1))


if __name__ == "__main__":
    main()
