"""Score calibration candidates on the strict unseen back tape.

Every candidate is scored:
  * 2026-01-01..2026-08-12, 224 start days, each run to the end of the window
  * all four tiers separately (1k, 10k, 25k, 100k)
  * real per-coin spread costs from spread_table.json (cost_mult=1.0)
  * tier slot caps and tier depth settings from race_grid.TIERS; candidate
    gate is applied (depth-gated candidates included)
  * raw live entry timing: timing=None (the setting's own thrust params, no
    racer_coin_timing.json coin overrides), matching racer_live.py
  * a candidate with coin_rule='learned_leader' uses the front learned-days
    leader for that tier (never chosen from the back tape)
  * a tier clears the project's 75% bar only when it has at least one winning
    path and closed-trade win rate > 0.75 (contest_score.py rule)
  * path win rate is also reported and checked against 75% separately

Run a shard:
  python calibration_scan.py --spec SPEC.json --out OUT.json
Test the live rule only:
  python calibration_scan.py --test-live --out test.json

Never writes racer_config.json and never sends pushes.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import calibration_eval as ce
import race_grid_core as core
import racer_learn as rl

TIERS = ("1k", "10k", "25k", "100k")


def score_setting(D, setting, leaders, timing=None):
    """Score one setting across all four tiers on the already-loaded back tape."""
    tiers = {}
    for tier in TIERS:
        ec = rl._cfg_for_eval(setting)
        only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
        ent, outs = core.get_outcomes(
            D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing=timing)
        coin = None
        coins = None
        if setting.get("coin_rule") == "learned_leader":
            coin = (leaders or {}).get(tier)
            coins = [coin] if coin else None
        states = ce.simulate(
            D, ec, ent, outs, tier, range(224), end_t=224 * 1440,
            cost_mult=1.0, coins=coins)
        t = ce.summarize(states)
        t["coin_rule"] = setting.get("coin_rule")
        t["leader_used"] = coin
        t["coin_set"] = [coin] if coin else "all 13 coins"
        t["pass_75_trade"] = bool(t["wins"] > 0 and t["trades"] > 0 and
                                  t["trade_win_rate"] > 0.75)
        t["pass_75_path"] = bool(t["paths"] > 0 and t["path_win_rate"] > 0.75)
        tiers[tier] = t
    trade_pass = [t for t in TIERS if tiers[t]["pass_75_trade"]]
    path_pass = [t for t in TIERS if tiers[t]["pass_75_path"]]
    min_twr = min((tiers[t]["trade_win_rate"] for t in TIERS), default=0.0)
    min_pwr = min((tiers[t]["path_win_rate"] for t in TIERS), default=0.0)
    total_trades = sum(tiers[t]["trades"] for t in TIERS)
    total_trade_wins = sum(tiers[t]["trade_wins"] for t in TIERS)
    total_paths = sum(tiers[t]["paths"] for t in TIERS)
    total_wins = sum(tiers[t]["wins"] for t in TIERS)
    return {
        "tiers": tiers,
        "tiers_pass_trade_75": trade_pass,
        "tiers_pass_path_75": path_pass,
        "all_tiers_pass_trade_75": len(trade_pass) == len(TIERS),
        "all_tiers_pass_path_75": len(path_pass) == len(TIERS),
        "trade_pass_count": len(trade_pass),
        "path_pass_count": len(path_pass),
        "min_tier_trade_win_rate": round(min_twr, 4),
        "min_tier_path_win_rate": round(min_pwr, 4),
        "total_trades": total_trades,
        "total_trade_wins": total_trade_wins,
        "total_paths": total_paths,
        "total_wins": total_wins,
    }


def run_spec(spec):
    ce.switch_tape("back")
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    results = []
    t0 = time.time()
    for cand in spec.get("candidates") or []:
        c0 = time.time()
        setting = cand["setting"]
        leaders = (spec.get("leaders") or {}).get(str(cand["id"]), {})
        scored = score_setting(D, setting, leaders, timing=None)
        results.append({
            "id": cand["id"],
            "origin": cand.get("origin"),
            "setting": setting,
            "leaders_used": leaders,
            "result": scored,
            "elapsed_s": round(time.time() - c0, 2),
        })
        t = scored["tiers"]
        print(f"cand {cand['id']} origin={cand.get('origin')} "
              f"trade_pass={scored['trade_pass_count']}/4 "
              f"path_pass={scored['path_pass_count']}/4 "
              f"tWR={[t[x]['trade_win_rate'] for x in TIERS]} "
              f"pWR={[t[x]['path_win_rate'] for x in TIERS]} "
              f"wins={[t[x]['wins'] for x in TIERS]} "
              f"trades={[t[x]['trades'] for x in TIERS]} "
              f"elapsed={results[-1]['elapsed_s']}s", flush=True)
    return {
        "format": "scout_calibration_scan_result_v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "window": "strict unseen back tape 2026-01-01..2026-08-12, 224 start days",
        "starts": 224,
        "cost": "real per-coin spread cost from spread_table.json, cost_mult=1.0",
        "tier_rules": "race_grid.TIERS slot caps and depth limits; candidate gate applied",
        "timing": "raw (timing=None; live rule parameters, no coin overrides)",
        "bar": "per tier: closed-trade win rate > 0.75 and at least one winning path",
        "read_days_92_122": False,
        "results": results,
        "elapsed_s": round(time.time() - t0, 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec")
    ap.add_argument("--out", required=True)
    ap.add_argument("--test-live", action="store_true")
    args = ap.parse_args()
    if args.test_live:
        doc = json.loads((ROOT / "calibration_candidates.json").read_text(encoding="utf-8"))
        live = doc["live_setting"]
        spec = {"job_id": "live_test", "shard": 0,
                "candidates": [{"id": 0, "origin": "live_active", "setting": live}]}
    else:
        spec = json.loads((ROOT / args.spec).read_text(encoding="utf-8"))
    out = run_spec(spec)
    p = Path(args.out)
    if not p.is_absolute():
        p = ROOT / p
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(p)
    print(f"wrote {p} candidates={len(out['results'])} elapsed={out['elapsed_s']}s",
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
