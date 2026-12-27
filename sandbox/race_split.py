"""Split-tape contest evaluation.

Learn window = days 0-61 (minutes 0..89280).
Tune window  = days 62-91 (minutes 89280..132480).
Holdout      = days 92-122 (minutes 132480..end).

A setting may be chosen only from learn plus tune. The holdout is scored by
holdout_setting() and is never used to choose or rank a setting.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

LEARN_END = 62 * 1440
# Days 0-61 are learned. Days 62-91 are the tuning window. Days 92-122 are
# the holdout: they may be scored, never used to choose a setting.
TUNE_END = 92 * 1440
HOLDOUT_START = TUNE_END
HOLDOUT_END = None
TIERS = ("1k", "10k", "25k", "100k")


def _summary(st):
    return {
        "wins": st.get("wins"), "losses": st.get("losses"),
        "attempts": st.get("attempts"),
        "reached_12pct": bool((st.get("wins") or 0) > 0),
        "first_win_attempt": st.get("first_win_attempt"),
        "first_win_days": st.get("first_win_days"),
        "best_days": st.get("best_days"),
        "median_days": st.get("median_days"),
        "worst_bal_all": st.get("worst_bal"),
        "worst_winning_path": st.get("worst_winning_path"),
        "trades": st.get("trades"), "trade_wins": st.get("wins_trades"),
        "trade_losses": st.get("losses_trades"),
        "win_rate": round(float(st.get("win_rate") or 0.0), 4),
    }


def learned_coin_nets(setting, tier="1k", start=0, end=LEARN_END):
    """Rank coins only on a learned window (default days 0-61).

    Uses the same gate and outcomes as the setting. Returns per-coin net
    (gross minus cost) and pick count for the window. A shorter window is
    used to test whether the leader changes near the end of the learned half.
    """
    D = core._init_worker()
    ec = rl._cfg_for_eval(setting)
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
    res = {}
    for c in rg.COINS:
        e = ent[c]; o = outs[c]; si = ec["stop_idx"]
        net = 0.0; n = 0
        for i in range(len(e["t"])):
            t = int(e["t"][i])
            if t < start or t >= end:
                continue
            if not core._gate_ok(D, ent, c, i, ec["gate"], rg.TIERS[tier]["slot"],
                                 ec["goal"], D.cost[c]):
                continue
            g = float(o["exit_gross"][i, si])
            net += g - D.cost[c]
            n += 1
        res[c] = {"net": net, "trades": n}
    return res


def learned_leader(setting, tier="1k", start=0, end=LEARN_END):
    nets = learned_coin_nets(setting, tier, start, end)
    ranked = sorted(((v["net"], c, v["trades"]) for c, v in nets.items()
                     if v["trades"] > 0), reverse=True)
    if not ranked or not setting.get("coin_rule"):
        return None, nets
    return ranked[0][1], nets


def eval_setting(setting, tier="1k", start=0, end=None, coins=None, cost_mult=1.0):
    D = core._init_worker()
    ec = rl._cfg_for_eval(setting)
    if setting.get("coin_rule") == "learned_leader" and coins is None:
        leader, _ = learned_leader(setting, tier)
        if leader:
            coins = [leader]
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
    st = core.simulate_contest_sequence(
        D, ent, outs, tier, ec["risk_mode"], ec["risk_value"], ec["stop_idx"],
        ec["gate"], ec["floor_lock"], ec["goal"],
        start_t=start, end_t=end, coins=coins, cost_mult=cost_mult,
        no_rotate=bool(ec.get("no_rotate", False)),
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01))
    return st


def split_setting(setting, tier="1k", coins=None, cost_mult=1.0):
    """Score learned days 0-61 and tune days 62-91 only.

    Days 92-122 are the holdout. They are never part of this tuning score.
    """
    leader = None
    if setting.get("coin_rule") == "learned_leader" and coins is None:
        leader, nets = learned_leader(setting, tier)
        if leader:
            coins = [leader]
    learned = _summary(eval_setting(setting, tier, 0, LEARN_END, coins, cost_mult))
    unseen = _summary(eval_setting(setting, tier, LEARN_END, TUNE_END, coins, cost_mult))
    if leader:
        learned["leader"] = leader; unseen["leader"] = leader
    return {"learned": learned, "unseen": unseen,
            "window": {"learned": [0, LEARN_END], "tune": [LEARN_END, TUNE_END],
                       "holdout": [HOLDOUT_START, HOLDOUT_END]}}


def holdout_setting(setting, tier="1k", coins=None, cost_mult=1.0):
    """Score the holdout days 92-122. This result is never used to choose."""
    leader = None
    if setting.get("coin_rule") == "learned_leader" and coins is None:
        leader, _ = learned_leader(setting, tier)
        if leader:
            coins = [leader]
    out = _summary(eval_setting(setting, tier, HOLDOUT_START, None, coins, cost_mult))
    if leader:
        out["leader"] = leader
    out["window"] = [HOLDOUT_START, None]
    return out


def candidate_ok(unseen):
    """Overwatch candidate rule: pass (win +12% before floor) on tune 62-91."""
    return bool(unseen and unseen.get("wins", 0) > 0)


def rank_unseen(unseen):
    """Rank the tune-window result toward >75% trade win rate and faster days."""
    if not unseen or unseen.get("wins", 0) <= 0:
        return (0, 0, 0, -1e18, -1e18)
    wr = float(unseen.get("win_rate") or 0.0)
    best = unseen.get("best_days")
    first = unseen.get("first_win_attempt")
    return (1,
            1 if wr > 0.75 else 0,
            -float(best if best is not None else 1e9),
            int(unseen.get("wins") or 0),
            -(float(first) if first is not None else 1e9))


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--setting", default=None, help="JSON setting; default active")
    ap.add_argument("--out", default="split_results.json")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    setting = json.loads(a.setting) if a.setting else cfg.get("active_setting")
    out = {"setting": setting, "tiers": {}}
    for tier in TIERS:
        out["tiers"][tier] = split_setting(setting, tier)
    out_path = ROOT / a.out
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    for t in TIERS:
        x = out["tiers"][t]
        L, U = x["learned"], x["unseen"]
        print(f"{t:>4} learned: win={L['wins']}/{L['attempts']} best={L['best_days']} wr={L['win_rate']} "
              f"| unseen: win={U['wins']}/{U['attempts']} best={U['best_days']} "
              f"worst_win={U['worst_winning_path']} worst_all={U['worst_bal_all']} wr={U['win_rate']}")
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
