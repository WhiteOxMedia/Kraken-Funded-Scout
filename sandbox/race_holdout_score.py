"""Score the frozen setting on the days 92-122 holdout. Never chooses.

The setting is read from holdout_freeze.json. This script does not write the
active config and does not tune any value. It reports paths, wins, floor hits,
closed-trade win rate, path win rate, and mean days per win for every tier.
"""
import argparse
import hashlib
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

TIERS = ("1k", "10k", "25k", "100k")
STARTS = list(range(92, 123))


def summarize(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    trade_wins = sum(int(s.get("wins_trades") or 0) for s in states)
    days = [d for s in states for d in (s.get("win_days") or [])]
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
        "days_per_win_mean": round(statistics.mean(days), 4) if days else None,
        "days_per_win_median": round(statistics.median(days), 4) if days else None,
        "days_per_win_best": round(min(days), 4) if days else None,
        "worst_bal": round(min(worst), 2) if worst else None,
    }


def score_tier(setting, tier, starts):
    ec = rl._cfg_for_eval(setting)
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")
    leader, _ = sp.learned_leader(setting, tier)
    rows = []
    for day in starts:
        st = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=int(day) * 1440, coins=[leader] if leader else None,
            no_rotate=bool(ec.get("no_rotate", False)),
            streak_pause_count=ec.get("streak_pause_count"),
            streak_pause_hours=ec.get("streak_pause_hours"),
            attempt_loss_stop=ec.get("attempt_loss_stop"),
            loss_size_step=ec.get("loss_size_step"),
            loss_size_min=ec.get("loss_size_min", 0.25),
            leader_recover_after=ec.get("leader_recover_after"),
            leader_recover_pct=ec.get("leader_recover_pct", 0.01))
        rows.append(st)
    out = summarize(rows)
    out["leader"] = leader
    out["starts"] = len(rows)
    out["per_start"] = [
        {"start_day": int(day), "wins": int(st.get("wins") or 0),
         "losses": int(st.get("losses") or 0),
         "floor_hits": int(st.get("losses") or 0),
         "trades": int(st.get("trades") or 0),
         "trade_wins": int(st.get("wins_trades") or 0),
         "win_days": st.get("win_days") or [],
         "unfinished": bool(st.get("unfinished"))}
        for day, st in zip(starts, rows)
    ]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", default="holdout_freeze.json")
    ap.add_argument("--out", default="holdout_results.json")
    a = ap.parse_args()
    freeze = json.loads((ROOT / a.freeze).read_text(encoding="utf-8"))
    setting = freeze["setting"]
    sha = hashlib.sha256(json.dumps(setting, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()
    if freeze.get("setting_sha256") and sha != freeze["setting_sha256"]:
        raise SystemExit("frozen setting hash mismatch")
    out = {
        "format": "scout_holdout_score_v1",
        "frozen_at": freeze.get("frozen_at"),
        "setting_sha256": sha,
        "holdout_days": "92-122",
        "starts": STARTS,
        "setting": setting,
        "tiers": {},
        "note": "Scored only. This script never writes the active config.",
    }
    for tier in TIERS:
        out["tiers"][tier] = score_tier(setting, tier, STARTS)
    (ROOT / a.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    lines = []
    lines.append(f"frozen_at {freeze.get('frozen_at')}  sha {sha[:12]}")
    lines.append(f"holdout days 92-122  starts {STARTS[0]}-{STARTS[-1]}  n={len(STARTS)}")
    lines.append(f"{'tier':>5} {'coin':<8} {'paths':>5} {'wins':>4} {'floor':>5} "
                 f"{'unfinished':>10} {'trade WR':>8} {'path WR':>7} {'mean days':>9}")
    for tier in TIERS:
        t = out["tiers"][tier]
        lines.append(f"{tier:>5} {str(t['leader']):<8} {t['paths']:>5} {t['wins']:>4} "
                     f"{t['floor_hits']:>5} {t['unfinished']:>10} "
                     f"{t['trade_win_rate']:>8.4f} {t['path_win_rate']:>7.4f} "
                     f"{str(t['days_per_win_mean']):>9}")
    txt = "\n".join(lines) + "\n"
    (ROOT / "holdout_report.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print(f"wrote {a.out} / holdout_report.txt")


if __name__ == "__main__":
    main()
