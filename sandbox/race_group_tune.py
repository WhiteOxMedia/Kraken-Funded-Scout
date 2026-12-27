"""Learn one trigger/wait/hold/trail setting for each speed group.

Only front days 0-61 are used. One tier (1k) learns the group value. Each
group is scored on its own coins, so every setting sees all coins in the
group and not one coin alone. Days 62-91 and 92-122 are not used here.
"""
from __future__ import annotations

import copy
import itertools
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl

OUT = ROOT / "group_settings.json"
GROUPS = json.loads((ROOT / "speed_groups.json").read_text(encoding="utf-8"))["groups"]
TEMPLATE = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))["active_setting"]
MINS = 24
MVS = [0.008, 0.015, 0.025, 0.040]
WAITS = [0, 5]
HOLDS = [120, 180, 240]
TRAILS = [None, 0.010, 0.025]
TUNE_END = 62 * 1440
_D = None


def _init():
    global _D
    _D = core._init_worker()


def _summary(st):
    wins = int(st.get("wins") or 0)
    losses = int(st.get("losses") or 0)
    trades = int(st.get("trades") or 0)
    return {
        "wins": wins, "losses": losses,
        "attempts": wins + losses,
        "trades": trades,
        "trade_wins": int(st.get("wins_trades") or 0),
        "trade_win_rate": round(float(st.get("win_rate") or 0.0), 4),
        "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
        "best_days": st.get("best_days"),
        "median_days": st.get("median_days"),
        "worst_bal": st.get("worst_bal"),
    }


def _rank(r):
    return (
        1 if r["wins"] > 0 else 0,
        r["wins"],
        1 if r["trade_win_rate"] > 0.75 else 0,
        r["trade_win_rate"],
        r["path_win_rate"],
        -float(r["best_days"]) if r["best_days"] is not None else -1e9,
        float(r["worst_bal"]) if r["worst_bal"] is not None else -1e18,
        r["trades"],
    )


def _task(item):
    group, mv, wait, hold, trail = item
    D = _D
    coins = list(GROUPS[group])
    try:
        D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
        s = copy.deepcopy(TEMPLATE)
        ec = rl._cfg_for_eval(s)
        only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
        timing = {c: {"wait_before_entry_min": int(wait)} for c in coins}
        ent, outs = core.get_outcomes(
            D, "thrust", {"mins": int(MINS), "mv": float(mv)}, "1k",
            ec["push_usd"], ec["goal"], trail, int(hold),
            ec["partial"], ec["partial_plan"], ec["ladder"], ec["ladder_plan"],
            only_si=only_si, timing=timing, coins=coins)
        kw = dict(
            streak_pause_count=ec.get("streak_pause_count"),
            streak_pause_hours=ec.get("streak_pause_hours"),
            attempt_loss_stop=ec.get("attempt_loss_stop"),
            loss_size_step=ec.get("loss_size_step"),
            loss_size_min=ec.get("loss_size_min", 0.25),
            leader_recover_after=ec.get("leader_recover_after"),
            leader_recover_pct=ec.get("leader_recover_pct", 0.01),
        )
        st = core.simulate_contest_sequence(
            D, ent, outs, "1k", ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=0, end_t=TUNE_END, coins=coins,
            no_rotate=bool(ec.get("no_rotate", False)), **kw)
        return {"group": group, "mv": mv, "wait": wait, "hold": hold,
                "trail": trail, "summary": _summary(st)}
    except Exception as e:
        return {"group": group, "mv": mv, "wait": wait, "hold": hold,
                "trail": trail, "error": f"{type(e).__name__}: {e}"}


def main():
    t0 = time.time()
    tasks = []
    for g in ("fast", "middle", "slow"):
        for mv, wait, hold, trail in itertools.product(MVS, WAITS, HOLDS, TRAILS):
            tasks.append((g, mv, wait, hold, trail))
    print(f"tuning {len(tasks)} group settings on days 0-61 (1k, group coins only)",
          flush=True)
    best = {}
    top = {g: [] for g in ("fast", "middle", "slow")}
    done = 0
    with mp.Pool(12, initializer=_init) as pool:
        for r in pool.imap_unordered(_task, tasks, chunksize=1):
            done += 1
            if "error" in r:
                if done <= 5 or done % 50 == 0:
                    print("error", r, flush=True)
                continue
            g = r["group"]
            r["rank"] = _rank(r["summary"])
            top[g].append(r)
            if g not in best or r["rank"] > best[g]["rank"]:
                best[g] = r
            if done % 50 == 0:
                print(f"[{done}/{len(tasks)}] {time.time()-t0:.1f}s", flush=True)
    out = {
        "format": "scout_group_settings_v1",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "window": {"learned_days": [0, 61], "tier": "1k",
                   "read_days_62_91": False, "read_days_92_122": False},
        "trigger_mins_fixed": MINS,
        "groups": {},
        "best": {},
        "top": {},
    }
    for g in ("fast", "middle", "slow"):
        rows = sorted(top[g], key=lambda r: r["rank"], reverse=True)
        out["groups"][g] = {"coins": list(GROUPS[g]), "n_candidates": len(rows)}
        out["top"][g] = rows[:10]
        if g in best:
            b = best[g]
            out["best"][g] = {
                "coins": list(GROUPS[g]),
                "settings": {
                    "mins": MINS,
                    "mv": b["mv"],
                    "wait": b["wait"],
                    "hold": b["hold"],
                    "trail": b["trail"],
                },
                "learned_summary": b["summary"],
            }
    OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for g in ("fast", "middle", "slow"):
        b = out["best"].get(g)
        print(g, b["settings"] if b else None,
              b["learned_summary"] if b else None, flush=True)
    print(f"wrote {OUT} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
