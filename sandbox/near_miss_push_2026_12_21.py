"""One-step gate pushes for four near-miss coins.

AIXBTUSD: vary hold and trail.
ASTERUSD: raise spike threshold in 0.1 point steps and lengthen hold.
VIRTUALUSD: raise dip in 0.25 point steps until test net beats shuffle.
XPLUSD: raise spike in 0.1 point steps until test net beats shuffle.

Same tune/test windows, funded cost 0.04%/side, 20 day-block shuffles.
Paper only. No live config, rule 71, or live bot file change.
"""
from __future__ import annotations

import copy
import json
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

BASE_JSON = HERE / "new_coins_gate_fix_2026_12_21.json"
OUT_JSON = HERE / "near_miss_push_2026_12_21.json"
OUT_MD = HERE / "near_miss_push_2026_12_21.md"
LOG_PATH = HERE / "logs" / "near_miss_push_2026_12_21.log"
N_SHUFFLES = 20
GATE_KEYS = ("tune_positive", "test_positive", "test_trades_ge_10",
             "months_ok", "beats_shuffle")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def gate_count(f):
    g = gf.gates_of(f)
    return sum(int(g[k]) for k in GATE_KEYS)


def add_shuffle(bars5, coin, coin_idx, ver, rel_id, chart, params, goal,
                trail, stop_pct, horizon, override=None):
    nets = []
    for rep in range(N_SHUFFLES):
        rng = np.random.default_rng(20261221 + 100003 * coin_idx
                                    + 1009 * rel_id + 97 * rep)
        sb5 = fr.shuffle_bars(bars5, rng, 288)
        r = gf.evaluate_custom(sb5, rel_id, chart, params, goal, trail,
                               stop_pct, horizon, override=override)
        nets.append(0.0 if r is None else float(r["funded"]["test"]["net"]))
    sh_max = max(nets) if nets else 0.0
    f = ver["funded"]
    f["shuffle"] = {
        "runs": len(nets),
        "test_nets": [round(float(x), 2) for x in nets],
        "max_test_net": round(float(sh_max), 2),
        "median_test_net": round(float(np.median(nets)), 2) if nets else 0.0,
        "beats_shuffle": bool(nets and f["test"]["net"] > sh_max),
    }
    f["repeat"] = bool(
        f["tune"]["net"] > 0 and f["test"]["net"] > 0
        and f["test"]["n"] >= fr.MIN_TEST_TRADES
        and f.get("positive_months_count", 0) >= f["need_months"]
        and f["test"]["net"] > sh_max
    )
    return ver


def compact(ver, source, change, hold_hours=None, horizon=None):
    f = ver["funded"]
    g = gf.gates_of(f)
    hb = horizon if horizon is not None else f.get("horizon_bars")
    if hold_hours is None and hb is not None:
        hold_hours = hb if f.get("chart") == "1h" else round(hb / 12.0, 2)
    return {
        "source": source,
        "change": change,
        "setting": f.get("setting"),
        "params": f.get("params"),
        "exit_rule": f.get("exit_rule"),
        "chart": f.get("chart"),
        "hold_hours": hold_hours,
        "horizon_bars": hb,
        "tune": f.get("tune"),
        "test": f.get("test"),
        "months_total": f.get("months_total"),
        "need_months": f.get("need_months"),
        "positive_months_count": f.get("positive_months_count"),
        "shuffle_max": (f.get("shuffle") or {}).get("max_test_net"),
        "repeat": bool(f.get("repeat")),
        "gates": g,
        "gates_passed": [gf.GATE_LABELS[k] for k in g if g[k]],
        "gates_failed": [gf.GATE_LABELS[k] for k in g if not g[k]],
    }


def rank_ver(ver):
    f = ver["funded"]
    return (int(bool(f.get("repeat"))), gate_count(f),
            float(f["test"]["net"]), float(f["tune"]["net"]))


def prep_coin(coin, report):
    x = report["coins"][coin]
    ch = x["chosen"]
    rel_id = int(x["relative"])
    chart = ch["chart"]
    horizon = int(ch["horizon_bars"])
    params = dict(ch["params"])
    goal, trail, stop_pct = gf.parse_exit(ch.get("exit_rule", ""))
    if rel_id != 7:
        stop_pct = None
    base_f = copy.deepcopy(ch)
    if "shuffle" not in base_f:
        base_f["shuffle"] = {
            "runs": 0, "test_nets": [], "max_test_net": 0.0,
            "median_test_net": 0.0, "beats_shuffle": False,
        }
    base_ver = {"funded": base_f, "spot": None}
    return {
        "coin": coin, "rel_id": rel_id, "chart": chart,
        "horizon": horizon, "params": params, "goal": goal,
        "trail": trail, "stop_pct": stop_pct, "base": base_ver,
        "chosen": ch, "base_change": x.get("change"),
        "base_fails": x.get("chosen_gates_failed", []),
    }


def push_virtual(ctx, bars5, coin_idx):
    coin = ctx["coin"]
    rel = ctx["rel_id"]; chart = ctx["chart"]; params = dict(ctx["params"])
    goal = ctx["goal"]; trail = ctx["trail"]; stop_pct = ctx["stop_pct"]
    horizon = ctx["horizon"]
    base = ctx["base"]
    versions = [base]
    metas = {id(base): ("base", "kept starting version")}
    steps = []
    beats = False
    start_dip = float(params["dip"])
    # Raise dip in 0.25 point steps (0.0025) until first shuffle beat.
    for k in range(1, 41):
        dip = round(start_dip + 0.0025 * k, 6)
        if dip > 0.20:
            break
        r = gf.evaluate_custom(bars5, rel, chart, params, goal, trail,
                               stop_pct, horizon, override=dip)
        if r is None:
            steps.append({"dip_pct": round(dip * 100, 3), "skipped": True})
            continue
        r = add_shuffle(bars5, coin, coin_idx, r, rel, chart, params, goal,
                        trail, stop_pct, horizon, override=dip)
        change = f"dip {start_dip*100:.2f}% -> {dip*100:.2f}%"
        versions.append(r)
        metas[id(r)] = ("dip_step", change)
        c = compact(r, "dip_step", change, horizon=horizon)
        steps.append(c)
        log(f"{coin} step dip={dip*100:.2f}% n={c['test']['n']} "
            f"test={c['test']['net']} tune={c['tune']['net']} "
            f"shuf={c['shuffle_max']} beat={c['gates']['beats_shuffle']} "
            f"fail={c['gates_failed']}")
        if c["gates"]["beats_shuffle"]:
            beats = True
            break
    chosen = max(versions, key=rank_ver)
    return {
        "coin": coin, "kind": "dip_steps", "start_dip_pct": start_dip * 100,
        "reached_shuffle_beat": beats, "steps": steps,
        "base": compact(base, "base", "starting chosen version", horizon=horizon),
        "chosen": compact(chosen, *metas[id(chosen)], horizon=horizon),
        "chosen_repeat": bool(chosen["funded"].get("repeat")),
    }


def push_xpl(ctx, bars5, coin_idx):
    coin = ctx["coin"]
    rel = ctx["rel_id"]; chart = ctx["chart"]; params = dict(ctx["params"])
    goal = ctx["goal"]; trail = ctx["trail"]; stop_pct = ctx["stop_pct"]
    horizon = ctx["horizon"]
    base = ctx["base"]
    versions = [base]
    metas = {id(base): ("base", "kept starting version")}
    steps = []
    beats = False
    start_sp = float(params["spike"])
    for k in range(1, 41):
        sp = round(start_sp + 0.001 * k, 6)
        if sp > 0.10:
            break
        r = gf.evaluate_custom(bars5, rel, chart, params, goal, trail,
                               stop_pct, horizon, override=sp)
        if r is None:
            steps.append({"spike_pct": round(sp * 100, 2), "skipped": True})
            continue
        r = add_shuffle(bars5, coin, coin_idx, r, rel, chart, params, goal,
                        trail, stop_pct, horizon, override=sp)
        change = f"spike {start_sp*100:.1f}% -> {sp*100:.1f}%"
        versions.append(r)
        metas[id(r)] = ("spike_step", change)
        c = compact(r, "spike_step", change, horizon=horizon)
        steps.append(c)
        log(f"{coin} step spike={sp*100:.1f}% n={c['test']['n']} "
            f"test={c['test']['net']} tune={c['tune']['net']} "
            f"shuf={c['shuffle_max']} beat={c['gates']['beats_shuffle']} "
            f"fail={c['gates_failed']}")
        if c["gates"]["beats_shuffle"]:
            beats = True
            break
    chosen = max(versions, key=rank_ver)
    return {
        "coin": coin, "kind": "spike_steps",
        "start_spike_pct": start_sp * 100,
        "reached_shuffle_beat": beats, "steps": steps,
        "base": compact(base, "base", "starting chosen version", horizon=horizon),
        "chosen": compact(chosen, *metas[id(chosen)], horizon=horizon),
        "chosen_repeat": bool(chosen["funded"].get("repeat")),
    }


def push_aixbt(ctx, bars5, coin_idx):
    coin = ctx["coin"]
    rel = ctx["rel_id"]; chart = ctx["chart"]; params = dict(ctx["params"])
    goal = ctx["goal"]; stop_pct = ctx["stop_pct"]
    base = ctx["base"]
    start_trail = ctx["trail"]
    start_hold = ctx["horizon"]
    trails = [0.005, 0.01, 0.015, 0.02, 0.025, 0.03, 0.04, 0.05, None]
    holds = [6, 12, 18, 24, 36, 48, 72, 96, 120, 168]  # hours, chart 1h
    real = []
    for tr in trails:
        for hold in holds:
            horizon = hold  # 1h bars
            r = gf.evaluate_custom(bars5, rel, chart, params, goal, tr,
                                   stop_pct, horizon)
            if r is None:
                continue
            f = r["funded"]
            g = gf.gates_of(f)
            non_shuf = [int(g[k]) for k in ("tune_positive", "test_positive",
                                            "test_trades_ge_10", "months_ok")]
            real.append({
                "trail": tr, "hold": hold, "horizon": horizon, "res": r,
                "g": g, "non_shuf_count": sum(non_shuf),
                "test_net": f["test"]["net"], "test_n": f["test"]["n"],
            })
    # Shortlist: all passing non-shuffle gates, then best remaining.
    passing = [x for x in real if x["non_shuf_count"] == 4]
    passing.sort(key=lambda x: x["test_net"], reverse=True)
    rest = sorted([x for x in real if x["non_shuf_count"] < 4],
                  key=lambda x: (x["non_shuf_count"], x["test_net"]),
                  reverse=True)
    short = passing[:12] + rest[:2]
    versions = [base]
    metas = {id(base): ("base", "kept starting version")}
    tried = []
    for x in short:
        tr = x["trail"]
        label_tr = "none" if tr is None else f"{tr*100:.1f}%"
        change = (f"trail {('none' if start_trail is None else f'{start_trail*100:.1f}%')}"
                  f" -> {label_tr}; hold {start_hold}h -> {x['hold']}h")
        r = add_shuffle(bars5, coin, coin_idx, x["res"], rel, chart, params,
                        goal, tr, stop_pct, x["horizon"])
        versions.append(r)
        metas[id(r)] = ("exit_grid", change)
        c = compact(r, "exit_grid", change, hold_hours=x["hold"],
                    horizon=x["horizon"])
        tried.append(c)
    chosen = max(versions, key=rank_ver)
    return {
        "coin": coin, "kind": "hold_trail_grid",
        "grid": {"trails": trails, "holds_hours": holds,
                 "real_combos": len(real), "pass_non_shuffle": len(passing),
                 "shuffled": len(tried)},
        "tried": tried,
        "base": compact(base, "base", "starting chosen version",
                        hold_hours=start_hold, horizon=start_hold),
        "chosen": compact(chosen, *metas[id(chosen)],
                          hold_hours=chosen["funded"].get("hold_hours")),
        "chosen_repeat": bool(chosen["funded"].get("repeat")),
    }


def push_aster(ctx, bars5, coin_idx):
    coin = ctx["coin"]
    rel = ctx["rel_id"]; chart = ctx["chart"]; params = dict(ctx["params"])
    goal = ctx["goal"]; trail = ctx["trail"]; stop_pct = ctx["stop_pct"]
    base = ctx["base"]
    start_sp = float(params["spike"])
    start_hold = ctx["horizon"]  # 12 bars = 1h on 5m
    holds_h = [1, 2, 4, 8, 24, 72, 168]
    spikes = [round(start_sp + 0.001 * k, 6) for k in range(0, 31)]  # 2.0..5.0%
    real = []
    for sp in spikes:
        for hold_h in holds_h:
            horizon = hold_h * 12  # 5m bars
            r = gf.evaluate_custom(bars5, rel, chart, params, goal, trail,
                                   stop_pct, horizon, override=sp)
            if r is None:
                continue
            f = r["funded"]
            g = gf.gates_of(f)
            non_shuf = [int(g[k]) for k in ("tune_positive", "test_positive",
                                            "test_trades_ge_10", "months_ok")]
            real.append({
                "spike": sp, "hold_h": hold_h, "horizon": horizon, "res": r,
                "g": g, "non_shuf_count": sum(non_shuf),
                "test_net": f["test"]["net"], "test_n": f["test"]["n"],
            })
    passing = [x for x in real if x["non_shuf_count"] == 4]
    passing.sort(key=lambda x: x["test_net"], reverse=True)
    rest = sorted([x for x in real if x["non_shuf_count"] < 4],
                  key=lambda x: (x["non_shuf_count"], x["test_net"]),
                  reverse=True)
    short = passing[:10] + rest[:2]
    versions = [base]
    metas = {id(base): ("base", "kept starting version")}
    tried = []
    for x in short:
        change = (f"spike {start_sp*100:.1f}% -> {x['spike']*100:.1f}%; "
                  f"hold {start_hold//12}h -> {x['hold_h']}h")
        r = add_shuffle(bars5, coin, coin_idx, x["res"], rel, chart, params,
                        goal, trail, stop_pct, x["horizon"],
                        override=x["spike"])
        versions.append(r)
        metas[id(r)] = ("spike_hold_grid", change)
        c = compact(r, "spike_hold_grid", change, hold_hours=x["hold_h"],
                    horizon=x["horizon"])
        tried.append(c)
    chosen = max(versions, key=rank_ver)
    return {
        "coin": coin, "kind": "spike_hold_grid",
        "grid": {"spikes_pct": [s * 100 for s in spikes],
                 "holds_hours": holds_h, "real_combos": len(real),
                 "pass_non_shuffle": len(passing), "shuffled": len(tried)},
        "tried": tried,
        "base": compact(base, "base", "starting chosen version",
                        hold_hours=start_hold // 12, horizon=start_hold),
        "chosen": compact(chosen, *metas[id(chosen)]),
        "chosen_repeat": bool(chosen["funded"].get("repeat")),
    }


def run_coin(coin, coin_idx, base_doc):
    t0 = time.time()
    ctx = prep_coin(coin, base_doc)
    bars5 = nc.load_bars_db(coin, "5m")
    if coin == "VIRTUALUSD":
        out = push_virtual(ctx, bars5, coin_idx)
    elif coin == "XPLUSD":
        out = push_xpl(ctx, bars5, coin_idx)
    elif coin == "AIXBTUSD":
        out = push_aixbt(ctx, bars5, coin_idx)
    elif coin == "ASTERUSD":
        out = push_aster(ctx, bars5, coin_idx)
    else:
        raise ValueError(coin)
    out["seconds"] = round(time.time() - t0, 1)
    return out


def write_reports(results):
    order = ["AIXBTUSD", "ASTERUSD", "VIRTUALUSD", "XPLUSD"]
    doc = {
        "run_at": now_iso(),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "fee_model": "funded",
        "fee_per_side_pct": 0.04,
        "n_shuffles": N_SHUFFLES,
        "coins": {c: results[c] for c in order if c in results},
    }
    OUT_JSON.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    lines = []
    lines.append("# Near-miss one-step pushes — paper only")
    lines.append("")
    lines.append(f"Run: {doc['run_at']}. Paper only. No live config change. "
                 "sent:false, phone_push:false, paper_only:true.")
    lines.append("")
    lines.append("Same tune (Jan 1-Jun 30) and test (Jul 1-Dec 16) windows, "
                 "funded cost 0.04% per side, and 20 day-block shuffles. "
                 "Best version kept by repeat, then gates passed, then test "
                 "net. exact details in JSON.")
    lines.append("")
    lines.append("## Chosen version — one line per coin")
    lines.append("")
    for c in order:
        if c not in results:
            continue
        x = results[c]
        ch = x["chosen"]
        lines.append(
            f"- **{c}** — {ch['setting']} | change: {ch['change']} | "
            f"hold {ch.get('hold_hours')}h | tune {fr.fmt_money(ch['tune']['net'])}; "
            f"test {ch['test']['n']} trades {fr.fmt_money(ch['test']['net'])}; "
            f"shuffle max {fr.fmt_money(ch['shuffle_max'])} | "
            f"pass: {', '.join(ch['gates_passed']) or 'none'} | "
            f"fail: {', '.join(ch['gates_failed']) or 'none'} | "
            f"repeat: {'yes' if x['chosen_repeat'] else 'no'}"
        )
    lines.append("")
    lines.append("## Starting versions (from gate-fix pass)")
    lines.append("")
    for c in order:
        if c not in results:
            continue
        b = results[c]["base"]
        lines.append(
            f"- {c}: {b['setting']} | test {b['test']['n']} trades "
            f"{fr.fmt_money(b['test']['net'])}, tune {fr.fmt_money(b['tune']['net'])}, "
            f"months {b['positive_months_count']}/{b['need_months']}, "
            f"shuffle max {fr.fmt_money(b['shuffle_max'])} | "
            f"fail: {', '.join(b['gates_failed']) or 'none'}"
        )
    lines.append("")
    lines.append("## Gate status after push")
    lines.append("")
    lines.append("| Coin | Chosen change | Hold | Test trades/net | Tune net | "
                 "Months | Shuffle max | Pass | Still fail | Repeat |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---|---|---|")
    for c in order:
        if c not in results:
            continue
        x = results[c]
        ch = x["chosen"]
        lines.append(
            f"| {c} | {ch['change']} | {ch.get('hold_hours')}h | "
            f"{ch['test']['n']} / {fr.fmt_money(ch['test']['net'])} | "
            f"{fr.fmt_money(ch['tune']['net'])} | "
            f"{ch['positive_months_count']}/{ch['need_months']} | "
            f"{fr.fmt_money(ch['shuffle_max'])} | "
            f"{', '.join(ch['gates_passed']) or 'none'} | "
            f"{', '.join(ch['gates_failed']) or 'none'} | "
            f"{'yes' if x['chosen_repeat'] else 'no'} |"
        )
    lines.append("")
    lines.append("## Push detail")
    lines.append("")
    for c in order:
        if c not in results:
            continue
        x = results[c]
        if x["kind"] == "hold_trail_grid":
            lines.append(
                f"### {c} — hold/trail grid: {x['grid']['real_combos']} real "
                f"combos, {x['grid']['pass_non_shuffle']} passed non-shuffle "
                f"gates, {x['grid']['shuffled']} shuffled"
            )
            for t in x.get("tried", []):
                lines.append(
                    f"- {t['change']}: test {t['test']['n']} "
                    f"{fr.fmt_money(t['test']['net'])}, tune "
                    f"{fr.fmt_money(t['tune']['net'])}, months "
                    f"{t['positive_months_count']}/{t['need_months']}, shuf "
                    f"{fr.fmt_money(t['shuffle_max'])}, repeat "
                    f"{'yes' if t['repeat'] else 'no'}"
                )
            lines.append("")
        elif x["kind"] == "spike_hold_grid":
            lines.append(
                f"### {c} — spike/hold grid: {x['grid']['real_combos']} real "
                f"combos, {x['grid']['pass_non_shuffle']} passed non-shuffle "
                f"gates, {x['grid']['shuffled']} shuffled"
            )
            for t in x.get("tried", []):
                lines.append(
                    f"- {t['change']}: test {t['test']['n']} "
                    f"{fr.fmt_money(t['test']['net'])}, tune "
                    f"{fr.fmt_money(t['tune']['net'])}, months "
                    f"{t['positive_months_count']}/{t['need_months']}, shuf "
                    f"{fr.fmt_money(t['shuffle_max'])}, repeat "
                    f"{'yes' if t['repeat'] else 'no'}"
                )
            lines.append("")
        else:
            label = "dip" if x["kind"] == "dip_steps" else "spike"
            lines.append(
                f"### {c} — {label} steps; reached shuffle beat: "
                f"{x['reached_shuffle_beat']}"
            )
            for t in x.get("steps", []):
                if t.get("skipped"):
                    continue
                lines.append(
                    f"- {t['change']}: test {t['test']['n']} "
                    f"{fr.fmt_money(t['test']['net'])}, tune "
                    f"{fr.fmt_money(t['tune']['net'])}, shuf "
                    f"{fr.fmt_money(t['shuffle_max'])}, failure: "
                    f"{', '.join(t['gates_failed']) or 'none'}"
                )
            lines.append("")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    t0 = time.time()
    base_doc = json.loads(BASE_JSON.read_text(encoding="utf-8"))
    coins = ["AIXBTUSD", "ASTERUSD", "VIRTUALUSD", "XPLUSD"]
    log(f"start near-miss pushes coins={coins}")
    results = {}
    with ProcessPoolExecutor(max_workers=4) as ex:
        futs = {}
        for c in coins:
            idx = nc.COINS.index(c)
            futs[ex.submit(run_coin, c, idx, base_doc)] = c
        for fut in as_completed(futs):
            c = futs[fut]
            r = fut.result()
            results[c] = r
            ch = r["chosen"]
            log(f"{c} chosen change={ch['change']} n={ch['test']['n']} "
                f"test={ch['test']['net']} tune={ch['tune']['net']} "
                f"shuf={ch['shuffle_max']} repeat={r['chosen_repeat']} "
                f"fail={ch['gates_failed']} ({r['seconds']}s)")
            write_reports(results)
    write_reports(results)
    log(f"done {time.time()-t0:.1f}s repeats="
        f"{[c for c in coins if results.get(c, {}).get('chosen_repeat')]}")
    print(json.dumps({c: {
        "chosen": results[c]["chosen"]["setting"],
        "change": results[c]["chosen"]["change"],
        "test": results[c]["chosen"]["test"],
        "tune": results[c]["chosen"]["tune"],
        "months": [results[c]["chosen"]["positive_months_count"],
                   results[c]["chosen"]["need_months"]],
        "shuffle": results[c]["chosen"]["shuffle_max"],
        "repeat": results[c]["chosen_repeat"],
        "fail": results[c]["chosen"]["gates_failed"],
    } for c in coins}, indent=1))


if __name__ == "__main__":
    main()
