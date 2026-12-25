"""Score the current Overwatch setting on the back tape only.

Front tape is used only to learn the leader coin, on days 0-61.  The setting
is not changed here.  Days 92-122 are not read.

Back tape: 1 Jan 2026 00:00 UTC -> 21 Sep 2026 00:00 UTC (263 days, 13 coins).
The last 39 days (13 Aug - 21 Sep) overlap the front tape; the strict unseen
score uses 1 Jan - 12 Aug (224 days / 224 start days).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl
import race_split as sp

TIERS = ("1k", "10k", "25k", "100k")


def summarize(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    early = sum(int(s.get("early_stops") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    trade_wins = sum(int(s.get("wins_trades") or 0) for s in states)
    days = [d for s in states for d in (s.get("win_days") or [])]
    worst = [s.get("worst_bal") for s in states if s.get("worst_bal") is not None]
    return {
        "starts": len(states),
        "paths": wins + losses,
        "wins": wins,
        "failed_paths": losses,
        "floor_hits": losses - early,
        "early_stops": early,
        "unfinished": sum(1 for s in states if s.get("unfinished")),
        "trades": trades,
        "trade_wins": trade_wins,
        "trade_win_rate": round(trade_wins / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
        "days_per_win_mean": round(statistics.mean(days), 4) if days else None,
        "worst_bal": round(min(worst), 2) if worst else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", default="1k")
    ap.add_argument("--full", action="store_true", help="also score 263 start days")
    ap.add_argument("--all-tiers", action="store_true")
    args = ap.parse_args()
    tiers = list(TIERS) if args.all_tiers else [args.tier]
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    setting = cfg["active_setting"]
    meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
    back_file = ROOT / meta["file"]
    if not back_file.exists():
        print(f"NOT READY: {back_file} is missing", flush=True)
        return 1
    t0 = time.time()
    out = {
        "setting": setting,
        "tape": meta,
        "tiers": {},
        "read_days_92_122": False,
    }
    # Learn leader on the front tape days 0-61 only, before switching tape.
    front = {}
    for tier in tiers:
        leader, nets = sp.learned_leader(setting, tier)
        front[tier] = (leader or "NEARUSD", nets)
    # Switch the simulator to the back tape in this fresh process.
    core._WORKER_DATA = None
    rg.use_tape(back_file, meta["t0"], meta["days"])
    core.T = rg.T
    for tier in tiers:
        leader, nets = front[tier]
        D = core._init_worker()
        D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
        ec = rl._cfg_for_eval(setting)
        only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
        ent, outs = core.get_outcomes(
            D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
        kw = dict(
            streak_pause_count=ec.get("streak_pause_count"),
            streak_pause_hours=ec.get("streak_pause_hours"),
            attempt_loss_stop=ec.get("attempt_loss_stop"),
            loss_size_step=ec.get("loss_size_step"),
            loss_size_min=ec.get("loss_size_min", 0.25),
            leader_recover_after=ec.get("leader_recover_after"),
            leader_recover_pct=ec.get("leader_recover_pct", 0.01),
        )

        def run(starts, end_t):
            states = []
            for day in starts:
                states.append(core.simulate_contest_sequence(
                    D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
                    ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
                    start_t=day * 1440, end_t=end_t, coins=[leader],
                    no_rotate=bool(ec.get("no_rotate", False)), **kw))
            return summarize(states)

        unseen_days = int(meta["unseen_days"])
        tier_out = {
            "leader_from_front_learned": leader,
            "front_learned_coin_nets": nets,
            "unseen_jan1_aug12": run(range(0, unseen_days), unseen_days * 1440),
        }
        if args.full:
            tier_out["full_back_jan1_sep21"] = run(range(0, meta["days"]), None)
        out["tiers"][tier] = tier_out
        print(f"TIER {tier} leader {leader}", flush=True)
        print(f"  unseen 1 Jan-12 Aug: {tier_out['unseen_jan1_aug12']}", flush=True)
        if "full_back_jan1_sep21" in tier_out:
            print(f"  full 1 Jan-21 Sep:   {tier_out['full_back_jan1_sep21']}", flush=True)
    out["elapsed_s"] = round(time.time() - t0, 2)
    (ROOT / "back_tape_score.json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote back_tape_score.json in {out['elapsed_s']}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
