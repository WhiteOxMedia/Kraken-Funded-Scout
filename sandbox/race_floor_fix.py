"""Test floor-hit fixes one at a time on the same unseen starts and learned half.

Baseline: active tier-1 setting, starts 62-91, each start to the end of tape.
Each variant changes one rule only. A variant is accepted only when the unseen
path win rate is above 50% and the unseen closed-trade win rate stays above 75%.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl
import race_split as sp

STARTS = list(range(62, 92))
TIER = "1k"


def load_setting():
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    return cfg.get("active_setting")


def coin_rank(setting):
    nets = sp.learned_coin_nets(setting, TIER)
    ranked = sorted(((v["net"], c) for c, v in nets.items() if v["trades"] > 0),
                    reverse=True)
    return [c for _, c in ranked]


def summarize(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    trade_wins = sum(int(s.get("wins_trades") or 0) for s in states)
    win_days = [d for s in states for d in (s.get("win_days") or [])]
    worst = [s.get("worst_bal") for s in states if s.get("worst_bal") is not None]
    return {
        "paths": wins + losses,
        "wins": wins,
        "losses": losses,
        "floor_hits": losses,
        "unfinished": sum(1 for s in states if s.get("unfinished")),
        "trades": trades,
        "trade_wins": trade_wins,
        "trade_win_rate": round(trade_wins / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
        "days_per_win_mean": round(statistics.mean(win_days), 4) if win_days else None,
        "days_per_win_median": round(statistics.median(win_days), 4) if win_days else None,
        "days_per_win_best": round(min(win_days), 4) if win_days else None,
        "worst_bal": round(min(worst), 2) if worst else None,
    }


def run_variant(setting, *, hold=None, goal=None, daily_loss_limit=None,
                size_after_loss=None, stop_scale=1.0,
                switch_after_losses=None, switch_coins=None,
                block_hours=None):
    ec = rl._cfg_for_eval(setting)
    if hold is not None:
        ec["hold"] = int(hold)
    if goal is not None:
        ec["goal"] = float(goal)
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], TIER, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
    coins = [switch_coins[0]] if switch_coins else [sp.learned_leader(setting, TIER)[0]]
    unseen = []
    for day in STARTS:
        unseen.append(core.simulate_contest_sequence(
            D, ent, outs, TIER, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=day * 1440, coins=coins, no_rotate=bool(ec.get("no_rotate", False)),
            daily_loss_limit=daily_loss_limit, size_after_loss=size_after_loss,
            stop_scale=stop_scale, switch_after_losses=switch_after_losses,
            switch_coins=switch_coins, block_hours=block_hours))
    learned = core.simulate_contest_sequence(
        D, ent, outs, TIER, ec["risk_mode"], ec["risk_value"],
        ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
        start_t=0, end_t=sp.LEARN_END, coins=coins,
        no_rotate=bool(ec.get("no_rotate", False)),
        daily_loss_limit=daily_loss_limit, size_after_loss=size_after_loss,
        stop_scale=stop_scale, switch_after_losses=switch_after_losses,
        switch_coins=switch_coins, block_hours=block_hours)
    return summarize(unseen), summarize([learned])


def main():
    setting = load_setting()
    ranked = coin_rank(setting)
    leader = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    base_u, base_l = run_variant(setting)
    variants = []

    def add(name, **kw):
        u, l = run_variant(setting, **kw)
        variants.append({"name": name, "args": kw, "unseen": u, "learned": l})

    for v in (0.01, 0.015, 0.02, 0.03):
        add(f"daily_loss_limit_{v}", daily_loss_limit=v)
    for v in (0.5, 0.25):
        add(f"size_after_loss_{v}", size_after_loss=v)
    for v in (1.25, 1.5):
        add(f"stop_scale_{v}", stop_scale=v)
    for v in (120, 60, 30):
        add(f"hold_{v}", hold=v)
    if second:
        for v in (2, 3):
            add(f"switch_after_{v}_to_{second}", switch_after_losses=v,
                switch_coins=[leader, second])
    # Hours from the floor-cause report, biggest loss first.
    hours = [12, 17, 22, 21, 13, 7, 1]
    for n in (1, 2, 3):
        add(f"block_top_{n}_hours", block_hours=hours[:n])

    accepted = []
    for v in variants:
        u = v["unseen"]
        ok = (u["path_win_rate"] > 0.50 and u["trade_win_rate"] > 0.75
              and u["wins"] > 0 and v["learned"]["wins"] > 0)
        v["accepted"] = bool(ok)
        if ok:
            accepted.append(v)

    out = {
        "setting": setting,
        "leader": leader,
        "second": second,
        "starts": STARTS,
        "baseline": {"unseen": base_u, "learned": base_l},
        "variants": variants,
        "accepted": [v["name"] for v in accepted],
        "rule": "unseen path win rate > 0.50 and unseen trade win rate > 0.75; learned half must win",
    }
    (ROOT / "floor_fix_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    lines = []
    lines.append(f"leader {leader}  second {second}")
    lines.append(f"baseline unseen: paths {base_u['paths']} wins {base_u['wins']} floor {base_u['floor_hits']} "
                 f"trade_wr {base_u['trade_win_rate']:.4f} path_wr {base_u['path_win_rate']:.4f} "
                 f"days {base_u['days_per_win_mean']}")
    lines.append(f"baseline learned: paths {base_l['paths']} wins {base_l['wins']} floor {base_l['floor_hits']} "
                 f"trade_wr {base_l['trade_win_rate']:.4f} path_wr {base_l['path_win_rate']:.4f} "
                 f"days {base_l['days_per_win_mean']}")
    lines.append("")
    lines.append(f"{'variant':<28} {'U paths':>7} {'U wins':>6} {'U floor':>7} {'U trade':>8} {'U path':>7} {'U days':>7} {'L wins':>6} {'L trade':>8} {'ok':>3}")
    for v in variants:
        u, l = v["unseen"], v["learned"]
        lines.append(f"{v['name']:<28} {u['paths']:>7} {u['wins']:>6} {u['floor_hits']:>7} "
                     f"{u['trade_win_rate']:>8.4f} {u['path_win_rate']:>7.4f} "
                     f"{str(u['days_per_win_mean']):>7} {l['wins']:>6} {l['trade_win_rate']:>8.4f} "
                     f"{'YES' if v['accepted'] else 'no':>3}")
    lines.append("")
    lines.append("accepted: " + (", ".join(out["accepted"]) if out["accepted"] else "none"))
    txt = "\n".join(lines) + "\n"
    (ROOT / "floor_fix_results.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print("wrote floor_fix_results.json / floor_fix_results.txt")


if __name__ == "__main__":
    main()
