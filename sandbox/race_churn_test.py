"""Test churn brakes on the two allowed halves only.

Learned half: starts 0..61, each run ends at day 62.
Tune half:    starts 62..91, each run ends at day 92.
Days 92-122 are never read.
"""
from __future__ import annotations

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

TIER = "1k"
LEARN_STARTS = list(range(0, 62))
TUNE_STARTS = list(range(62, 92))


def load_setting():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    return cfg["active_setting"]


def summarize(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    early = sum(int(s.get("early_stops") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    trade_wins = sum(int(s.get("wins_trades") or 0) for s in states)
    days = [d for s in states for d in (s.get("win_days") or [])]
    worst = [s.get("worst_bal") for s in states if s.get("worst_bal") is not None]
    return {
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
    setting = load_setting()
    ec = rl._cfg_for_eval(setting)
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], TIER, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
    nets = sp.learned_coin_nets(setting, TIER)
    ranked = [c for c, v in sorted(nets.items(),
                                   key=lambda kv: (-kv[1]["net"], kv[0]))
              if v["trades"] > 0]
    leader, _ = sp.learned_leader(setting, TIER)
    second = next((c for c in ranked if c != leader), None)
    print(f"leader {leader} second {second}", flush=True)

    def run(starts, end_t, coins, **kw):
        states = []
        for day in starts:
            states.append(core.simulate_contest_sequence(
                D, ent, outs, TIER, ec["risk_mode"], ec["risk_value"],
                ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
                start_t=day * 1440, end_t=end_t, coins=coins,
                no_rotate=bool(ec.get("no_rotate", False)), **kw))
        return summarize(states)

    def run_both(coins, **kw):
        t = time.time()
        L = run(LEARN_STARTS, sp.LEARN_END, coins, **kw)
        U = run(TUNE_STARTS, sp.TUNE_END, coins, **kw)
        return {"learned": L, "tune": U, "elapsed_s": round(time.time() - t, 2)}

    base = run_both([leader])
    variants = []

    def add(name, direction, coins=None, **kw):
        coins = coins or [leader]
        res = run_both(coins, **kw)
        res["name"] = name
        res["direction"] = direction
        res["args"] = {k: v for k, v in kw.items()}
        res["coins"] = coins
        variants.append(res)
        L, U = res["learned"], res["tune"]
        print(f"{name:<34} L {L['wins']:>3}/{L['paths']:<3} floor {L['floor_hits']:>3} "
              f"stop {L['early_stops']:>2} tw {L['trade_win_rate']:.3f} pw {L['path_win_rate']:.3f} | "
              f"T {U['wins']:>3}/{U['paths']:<3} floor {U['floor_hits']:>3} "
              f"stop {U['early_stops']:>2} tw {U['trade_win_rate']:.3f} pw {U['path_win_rate']:.3f} "
              f"[{res['elapsed_s']}s]", flush=True)

    # 1. pause after N consecutive losses for H hours
    for n, h in ((2, 2), (2, 4), (2, 8), (2, 12), (3, 4), (3, 8), (3, 12), (3, 24), (4, 8)):
        add(f"pause_{n}L_{h}h", "pause", streak_pause_count=n,
            streak_pause_hours=h)

    # 2. stop attempt early at cumulative loss fraction
    for v in (0.005, 0.0075, 0.01, 0.015, 0.02, 0.025, 0.03):
        add(f"attempt_stop_{v}", "attempt_stop", attempt_loss_stop=v)

    # 3. smaller size after each loss; full size after a win
    for v in (0.75, 0.6, 0.5, 0.4, 0.25):
        add(f"loss_size_step_{v}", "loss_size", loss_size_step=v,
            loss_size_min=0.25)

    # 4. leave leader after loss streak; return after price recovery
    for n in (2, 3):
        for pct in (0.005, 0.01, 0.02, 0.03):
            add(f"leave_leader_{n}L_recover_{pct}", "leader_recover",
                coins=[leader, second], switch_coins=[leader, second],
                leader_recover_after=n, leader_recover_pct=pct)

    # 5. at most two coins (learned leader plus learned second)
    if second:
        add(f"two_coins_{leader}_{second}", "two_coins",
            coins=[leader, second])

    out = {
        "setting": setting,
        "leader": leader,
        "second": second,
        "ranked": ranked,
        "windows": {
            "learned": {"starts": [0, 61], "end_day": 62},
            "tune": {"starts": [62, 91], "end_day": 92},
            "holdout_days_92_122_read": False,
        },
        "baseline": base,
        "variants": variants,
    }
    (ROOT / "churn_results.json").write_text(json.dumps(out, indent=2),
                                              encoding="utf-8")
    print(f"\nbaseline learned {base['learned']}")
    print(f"baseline tune    {base['tune']}")
    print("wrote churn_results.json")


if __name__ == "__main__":
    main()
