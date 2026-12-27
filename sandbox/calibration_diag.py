"""Diagnose why the tune-window pass did not carry to the unseen back tape.

Run:
  python calibration_diag.py front
  python calibration_diag.py back

Writes calibration_front_diag.json and calibration_back_diag.json.
It never writes racer_config.json and never sends pushes.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import calibration_eval as ce
import race_grid as rg


def _front_task(args):
    tier, timing = args
    setting = ce.live_settings()
    t0 = time.time()
    D, ec, ent, outs = ce.build_context(setting, tier, "front", timing=timing)
    out = {}
    for label, starts, end_t, costs in (
        ("tune_single", [62], 92 * 1440, (1.0, 2.0)),
        ("tune_multi", list(range(62, 92)), 92 * 1440, (1.0, 2.0)),
        ("learned_multi", list(range(0, 62)), 62 * 1440, (1.0,)),
        ("holdout_multi", list(range(92, 123)), 123 * 1440, (1.0,)),
    ):
        for c in costs:
            st = ce.simulate(D, ec, ent, outs, tier, starts, end_t=end_t,
                             cost_mult=c)
            out[f"{label}_cost{str(c).replace('.', 'p')}"] = ce.summarize(st)
    out["coin_nets_learned"] = ce.front_coin_nets(setting, tier, timing=timing)
    ranked = sorted(((v["net"], c) for c, v in out["coin_nets_learned"].items()
                     if v["trades"] > 0), reverse=True)
    out["top_coin_learned"] = ranked[0][1] if ranked else None
    out["elapsed_s"] = round(time.time() - t0, 2)
    return timing, tier, out


def run_front():
    tasks = [(t, tm) for tm in ("auto", None) for t in ce.TIERS]
    result = {"auto": {}, "raw": {}}
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(_front_task, a): a for a in tasks}
        for fut in as_completed(futs):
            timing, tier, out = fut.result()
            key = "auto" if timing == "auto" else "raw"
            result[key][tier] = out
            print(f"front {key:<4} {tier:<4} done {out['elapsed_s']}s", flush=True)
    result["elapsed_s"] = round(time.time() - t0, 2)
    result["setting"] = ce.live_settings()
    result["note"] = ("auto = simulator default timing='auto' (racer_coin_timing.json "
                      "overrides thrust lookback/move/wait hours); raw = timing=None "
                      "(live rule parameters used as written in racer_live.py)")
    p = ROOT / "calibration_front_diag.json"
    p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {p} in {result['elapsed_s']}s", flush=True)
    for key in ("auto", "raw"):
        print(f"\n=== {key} ===")
        for tier in ce.TIERS:
            x = result[key][tier]
            s = x["tune_single_cost1p0"]
            s2 = x["tune_single_cost2p0"]
            m = x["tune_multi_cost1p0"]
            print(f"{tier:>4} tune_single c1 wins={s['wins']}/{s['paths']} "
                  f"trades={s['trades']} tWR={s['trade_win_rate']} pWR={s['path_win_rate']} "
                  f"| c2 wins={s2['wins']}/{s2['paths']} trades={s2['trades']} "
                  f"tWR={s2['trade_win_rate']} | tune_multi c1 wins={m['wins']}/{m['paths']} "
                  f"trades={m['trades']} tWR={m['trade_win_rate']} pWR={m['path_win_rate']} "
                  f"| top_coin={x['top_coin_learned']}")


def _back_task(args):
    tier, timing, leader = args
    setting = ce.live_settings()
    t0 = time.time()
    D, ec, ent, outs = ce.build_context(setting, tier, "back", timing=timing)
    starts = list(range(224))
    end_t = 224 * 1440
    out = {"tape": "back_unseen_2026-01-01..2026-08-12", "tier": tier,
           "start_days": 224}
    base_states = ce.simulate(D, ec, ent, outs, tier, starts, end_t=end_t,
                              cost_mult=1.0)
    base = ce.summarize(base_states)
    base["per_start"] = ce.per_start(base_states, starts)
    out["full_cost1"] = base
    for label, kwargs in (
        ("full_cost0", dict(cost_mult=0.0)),
        ("full_cost2", dict(cost_mult=2.0)),
        ("full_depth_gate", dict(cost_mult=1.0, gate="depth")),
        ("full_no_hype", dict(cost_mult=1.0, coins=[c for c in rg.COINS
                                                    if c != "HYPEUSD"])),
    ):
        st = ce.simulate(D, ec, ent, outs, tier, starts, end_t=end_t, **kwargs)
        out[label] = ce.summarize(st)
    if leader:
        st = ce.simulate(D, ec, ent, outs, tier, starts, end_t=end_t,
                         cost_mult=1.0, coins=[leader])
        out["full_leader_only"] = {"coin": leader, "summary": ce.summarize(st)}
    # Fixed 30-day windows across the unseen tape (the tune window length).
    win_starts = list(range(0, 224 - 30 + 1))
    st = ce.simulate(D, ec, ent, outs, tier, win_starts,
                     end_fn=lambda d: (d + 30) * 1440, cost_mult=1.0)
    out["windows30_cost1"] = ce.window_summary(
        ce.per_start(st, win_starts), window_days=30)
    out["elapsed_s"] = round(time.time() - t0, 2)
    return timing, tier, out


def run_back():
    front_p = ROOT / "calibration_front_diag.json"
    if not front_p.exists():
        raise SystemExit("run `python calibration_diag.py front` first")
    front = json.loads(front_p.read_text(encoding="utf-8"))
    tasks = []
    for key, timing in (("auto", "auto"), ("raw", None)):
        for tier in ce.TIERS:
            leader = (front.get(key, {}).get(tier) or {}).get("top_coin_learned")
            tasks.append((tier, timing, leader))
    result = {"auto": {}, "raw": {}, "setting": ce.live_settings()}
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(_back_task, a): a for a in tasks}
        for fut in as_completed(futs):
            timing, tier, out = fut.result()
            key = "auto" if timing == "auto" else "raw"
            result[key][tier] = out
            print(f"back {key:<4} {tier:<4} done {out['elapsed_s']}s", flush=True)
    result["elapsed_s"] = round(time.time() - t0, 2)
    result["note"] = ("full_* = 224 start days, each run to 2026-08-12 close; "
                      "all four tiers apart; cost_mult multiplies real spread table cost; "
                      "depth gate is an extra filter test; windows30 = 195 independent "
                      "30-day windows (one per start day) matching the tune window length.")
    p = ROOT / "calibration_back_diag.json"
    p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {p} in {result['elapsed_s']}s", flush=True)
    for key in ("auto", "raw"):
        print(f"\n=== back {key} ===")
        for tier in ce.TIERS:
            x = result[key][tier]
            for k in ("full_cost0", "full_cost1", "full_cost2",
                      "full_depth_gate", "full_no_hype"):
                s = x[k]
                print(f"{tier:>4} {k:<16} paths={s['paths']} wins={s['wins']} "
                      f"trades={s['trades']} tWR={s['trade_win_rate']} "
                      f"pWR={s['path_win_rate']} floor={s['floor_hits']}")
            w = x["windows30_cost1"]
            print(f"{tier:>4} windows30        n={w['windows']} with_win={w['windows_with_win']} "
                  f"win_rate={w['windows_with_win_rate']} "
                  f"trade>75={w['windows_trade_gt_75']} "
                  f"win+trade>75={w['windows_win_and_trade_gt_75']} "
                  f"trades(min/med/max)={w['trades_min_med_max']}")
            if "full_leader_only" in x:
                s = x["full_leader_only"]["summary"]
                print(f"{tier:>4} leader_only({x['full_leader_only']['coin']}) "
                      f"paths={s['paths']} wins={s['wins']} trades={s['trades']} "
                      f"tWR={s['trade_win_rate']} pWR={s['path_win_rate']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["front", "back"])
    a = ap.parse_args()
    if a.mode == "front":
        run_front()
    else:
        run_back()


if __name__ == "__main__":
    main()
