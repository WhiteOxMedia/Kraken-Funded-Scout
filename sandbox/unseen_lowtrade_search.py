"""New unseen-day search after the ID 71 live switch (Dec 16).

Scores candidates built around the live ID 71 rule on the strict unseen back
tape (2026-01-01..2026-08-12, 224 start days), all four tiers separately,
with raw live entry timing (timing=None), real per-coin spread costs, tier
slot caps and gate/depth rules.

The focus is settings that trade less: higher entry move/lookback, entry
filters, churn pauses, larger fixed goal, longer holds, wider stops and exit
plans.  Never writes racer_config.json and never sends pushes.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TIERS = ("1k", "10k", "25k", "100k")
OUT_PATH = ROOT / "unseen_lowtrade_results.json"
CAND_PATH = ROOT / "unseen_lowtrade_candidates.json"


def base_setting():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    return copy.deepcopy(cfg["active_setting"])


def build_candidates():
    base = base_setting()
    out = []
    seen = set()

    def add(group, label, setting):
        key = json.dumps(setting, sort_keys=True, separators=(",", ":"))
        if key in seen:
            return
        seen.add(key)
        out.append({"id": len(out), "group": group, "label": label,
                    "setting": setting})

    def mod(group, label, **kw):
        s = copy.deepcopy(base)
        for k, v in kw.items():
            if k in ("mins", "mv"):
                s.setdefault("params", {})[k] = v
            else:
                s[k] = v
        add(group, label, s)

    add("baseline", "ID71 live baseline raw timing", base)
    # Higher entry move: fewer signals.
    for mv in (0.030, 0.035, 0.040, 0.050, 0.060, 0.080, 0.100):
        mod("mv", f"mins 24 mv {mv:g}", mv=mv)
    # Longer lookback: fewer signals / different thrust.
    for mins in (30, 45, 60, 90, 120):
        mod("mins", f"mins {mins} mv 0.025", mins=mins)
    # Combined selectivity.
    for mins, mv in ((30, 0.030), (30, 0.040), (60, 0.030), (60, 0.040),
                     (60, 0.050), (120, 0.040), (120, 0.050), (120, 0.060)):
        mod("mins_mv", f"mins {mins} mv {mv:g}", mins=mins, mv=mv)
    # Entry filters (fewer entries; these need live support before use).
    for g in ("depth", "btc_trend", "anti_chase", "vol_confirm",
              "spread_filter", "session_open", "loudest_hours",
              "history_spread_veto", "history_move_veto",
              "history_combo_veto"):
        mod("gate", f"gate {g}", gate=g)
    # Churn brake: pause after losing trades (fewer trades).
    for cnt, hrs in ((2, 4), (2, 8), (2, 24), (3, 8), (3, 24)):
        mod("pause", f"pause after {cnt} losses for {hrs}h",
            streak_pause_count=cnt, streak_pause_hours=hrs)
    # Larger fixed profit goal.
    for goal in (0.010, 0.012, 0.015, 0.020, 0.025, 0.030):
        mod("goal", f"goal {goal:g}", goal=goal)
    # Larger goal plus more selective entry.
    for label, kw in (
        ("goal 0.012 mv 0.030", {"goal": 0.012, "mv": 0.030}),
        ("goal 0.015 mv 0.030", {"goal": 0.015, "mv": 0.030}),
        ("goal 0.012 mins 60 mv 0.030", {"goal": 0.012, "mins": 60, "mv": 0.030}),
        ("goal 0.015 mv 0.035", {"goal": 0.015, "mv": 0.035}),
    ):
        mod("goal_entry", label, **kw)
    # Longer holds.
    for hold in (240, 360, 480, 1440):
        mod("hold", f"hold {hold}", hold=hold)
    # Stops.
    for stop in (0.030, 0.040, 0.060, 0.075):
        mod("stop", f"stop {stop:g}", stop=stop)
    # Exit plan shapes with the same goal.
    for p, la in (("none", "none"), ("half1", "none"),
                  ("none", "3step"), ("half2", "3step")):
        mod("plan", f"partial {p} ladder {la}", partial=p, ladder=la)
    # Trails (needs live support).
    for tr in (0.010, 0.020, 0.030):
        mod("trail", f"trail {tr:g}", trail=tr)
    return out


_W_D = None
_W_POOL = None


def _init_worker():
    global _W_D, _W_POOL
    import calibration_eval as ce
    import calibration_scan as scan
    import race_grid_core as core
    ce.switch_tape("back")
    _W_D = core._init_worker()
    _W_D.sig_cache.clear(); _W_D.entry_cache.clear(); _W_D.out_cache.clear()
    _W_POOL = scan


def _score(cand):
    global _W_D, _W_POOL
    t0 = time.time()
    scored = _W_POOL.score_setting(_W_D, cand["setting"], {}, timing=None)
    tiers = scored["tiers"]
    wins_all = [tiers[t]["path_win_rate"] for t in TIERS]
    wins_sum = sum(tiers[t]["wins"] for t in TIERS)
    paths_sum = sum(tiers[t]["paths"] for t in TIERS)
    trades_sum = sum(tiers[t]["trades"] for t in TIERS)
    return {
        "id": cand["id"],
        "group": cand["group"],
        "label": cand["label"],
        "setting": cand["setting"],
        "result": scored,
        "path_win_all": round(min(wins_all), 4),
        "path_win_avg": round(sum(wins_all) / 4.0, 4),
        "pooled_path_win_rate": round(wins_sum / paths_sum, 4) if paths_sum else 0.0,
        "pooled_trades": trades_sum,
        "total_paths": paths_sum,
        "total_wins": wins_sum,
        "elapsed_s": round(time.time() - t0, 2),
    }


def compact(row):
    r = row["result"]
    t = r["tiers"]
    return {
        "id": row["id"], "group": row["group"], "label": row["label"],
        "path_win_all": row["path_win_all"],
        "path_win_avg": row["path_win_avg"],
        "pooled_path_win_rate": row["pooled_path_win_rate"],
        "trade_pass_count": r["trade_pass_count"],
        "path_pass_count": r["path_pass_count"],
        "total_trades": row["pooled_trades"],
        "tiers": {
            tier: {k: t[tier][k] for k in (
                "paths", "wins", "losses", "floor_hits", "trades",
                "trade_wins", "trade_win_rate", "path_win_rate",
                "pass_75_trade", "pass_75_path", "worst_bal",
                "days_per_win_mean", "days_per_win_best")}
            for tier in TIERS
        },
    }


def main():
    workers = int(os.environ.get("SEARCH_WORKERS", "8"))
    cands = build_candidates()
    CAND_PATH.write_text(json.dumps({
        "format": "scout_unseen_lowtrade_candidates_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "window": "strict unseen back tape 2026-01-01..2026-08-12, 224 starts, all 4 tiers",
        "timing": "raw (timing=None, no coin overrides)",
        "cost": "real spread_table.json cost_mult=1.0",
        "count": len(cands), "candidates": cands}, indent=2) + "\n",
        encoding="utf-8")
    print(f"candidates={len(cands)} workers={workers}", flush=True)
    t0 = time.time()
    results = []
    with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker) as ex:
        futs = {ex.submit(_score, c): c for c in cands}
        for fut in __import__("concurrent.futures").futures.as_completed(futs):
            row = fut.result()
            results.append(row)
            t = row["result"]["tiers"]
            print(
                f"cand {row['id']:>2} {row['group']:<10} {row['label']:<28} "
                f"pWR={[t[x]['path_win_rate'] for x in TIERS]} "
                f"tWR={[t[x]['trade_win_rate'] for x in TIERS]} "
                f"wins={[t[x]['wins'] for x in TIERS]} "
                f"paths={[t[x]['paths'] for x in TIERS]} "
                f"trades={[t[x]['trades'] for x in TIERS]} "
                f"elapsed={row['elapsed_s']}s", flush=True)
            ordered = sorted(results, key=lambda z: z["id"])
            OUT_PATH.write_text(json.dumps({
                "format": "scout_unseen_lowtrade_results_v1",
                "at": datetime.now(timezone.utc).isoformat(),
                "window": "strict unseen back tape 2026-01-01..2026-08-12, 224 starts, all 4 tiers",
                "timing": "raw (timing=None)",
                "cost": "real spread_table.json cost_mult=1.0",
                "done": len(ordered), "total": len(cands),
                "elapsed_s": round(time.time() - t0, 1),
                "results": ordered}, separators=(",", ":")) + "\n",
                encoding="utf-8")
    ordered = sorted(results, key=lambda z: z["id"])
    # Ranking by pooled path win rate (contest wins / paths), then min tier.
    ranked = sorted(ordered, key=lambda z: (
        z["path_win_all"], z["pooled_path_win_rate"], -z["pooled_trades"]),
        reverse=True)
    baseline = ordered[0]
    summary = {
        "format": "scout_unseen_lowtrade_summary_v1",
        "at": datetime.now(timezone.utc).isoformat(),
        "count": len(ordered),
        "elapsed_s": round(time.time() - t0, 1),
        "baseline": compact(baseline),
        "top_by_path_win": [compact(x) for x in ranked[:15]],
        "top_fewer_trades": [compact(x) for x in sorted(
            ordered, key=lambda z: z["pooled_trades"])[:10]],
    }
    (ROOT / "unseen_lowtrade_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"DONE {len(ordered)} candidates in {summary['elapsed_s']}s", flush=True)
    print("BASELINE:", json.dumps(compact(baseline), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
