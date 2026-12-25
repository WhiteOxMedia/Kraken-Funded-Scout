"""Run one group contest shard from a spec file and write its result.

One shard = one tier + one group + one window.
Windows:
  learned     front tape days 0-61
  tune        front tape days 62-91
  back_unseen back tape strict unseen 1 Jan-12 Aug (224 start days)

Front days 92-122 are never read. This script only simulates; it does not
edit any rule or active setting.
"""
from __future__ import annotations

import argparse
import copy
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_grid as rg
import race_grid_core as core
import racer_learn as rl


def _now():
    return datetime.now(timezone.utc).isoformat()


def _summary(st):
    wins = int(st.get("wins") or 0)
    losses = int(st.get("losses") or 0)
    early = int(st.get("early_stops") or 0)
    trades = int(st.get("trades") or 0)
    tw = int(st.get("wins_trades") or 0)
    days = [float(d) for d in (st.get("win_days") or [])]
    return {
        "starts": 1,
        "attempts": wins + losses,
        "paths": wins + losses,
        "wins": wins,
        "failed_paths": losses,
        "losses": losses,
        "floor_hits": max(0, losses - early),
        "early_stops": early,
        "unfinished": bool(st.get("unfinished")),
        "trades": trades,
        "trade_wins": tw,
        "trade_losses": int(st.get("losses_trades") or 0),
        "trade_win_rate": round(float(st.get("win_rate") or 0.0), 4),
        "win_rate": round(float(st.get("win_rate") or 0.0), 4),
        "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
        "best_days": st.get("best_days"),
        "median_days": st.get("median_days"),
        "first_win_attempt": st.get("first_win_attempt"),
        "first_win_days": st.get("first_win_days"),
        "days_per_win_mean": round(statistics.mean(days), 4) if days else None,
        "worst_bal": round(float(st["worst_bal"]), 2) if st.get("worst_bal") is not None else None,
        "worst_winning_path": (round(float(st["worst_winning_path"]), 2)
                               if st.get("worst_winning_path") is not None else None),
        "pass_n": wins,
    }


def _back_summary(states):
    wins = sum(int(s.get("wins") or 0) for s in states)
    losses = sum(int(s.get("losses") or 0) for s in states)
    early = sum(int(s.get("early_stops") or 0) for s in states)
    trades = sum(int(s.get("trades") or 0) for s in states)
    tw = sum(int(s.get("wins_trades") or 0) for s in states)
    days = [d for s in states for d in (s.get("win_days") or [])]
    worst = [s.get("worst_bal") for s in states if s.get("worst_bal") is not None]
    bests = [float(d) for s in states for d in ([s.get("best_days")] if s.get("best_days") is not None else [])]
    return {
        "starts": len(states),
        "attempts": wins + losses,
        "paths": wins + losses,
        "wins": wins,
        "failed_paths": losses,
        "losses": losses,
        "floor_hits": max(0, losses - early),
        "early_stops": early,
        "unfinished": sum(1 for s in states if s.get("unfinished")),
        "trades": trades,
        "trade_wins": tw,
        "trade_losses": trades - tw,
        "trade_win_rate": round(tw / trades, 4) if trades else 0.0,
        "win_rate": round(tw / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / (wins + losses), 4) if (wins + losses) else 0.0,
        "best_days": min(bests) if bests else None,
        "median_days": round(float(statistics.median(bests)), 4) if bests else None,
        "first_win_attempt": None,
        "first_win_days": None,
        "days_per_win_mean": round(statistics.mean(days), 4) if days else None,
        "worst_bal": round(min(worst), 2) if worst else None,
        "worst_winning_path": None,
        "pass_n": wins,
    }


def _per_start(states):
    out = []
    for i, s in enumerate(states):
        out.append({
            "start_day": i,
            "wins": int(s.get("wins") or 0),
            "losses": int(s.get("losses") or 0),
            "floor_hits": max(0, int(s.get("losses") or 0) - int(s.get("early_stops") or 0)),
            "trades": int(s.get("trades") or 0),
            "trade_wins": int(s.get("wins_trades") or 0),
            "worst_bal": round(float(s["worst_bal"]), 2) if s.get("worst_bal") is not None else None,
        })
    return out


def run_spec(spec):
    tier = spec["tier"]
    group = spec["group"]
    window = spec["window"]
    coins = list(spec["coins"])
    gs = spec["setting"]
    base = copy.deepcopy(spec.get("base_setting") or {})
    base["family"] = "thrust"
    base["params"] = {"mins": int(gs.get("mins", 24)), "mv": float(gs["mv"])}
    base["trail"] = gs.get("trail")
    base["hold"] = int(gs["hold"])
    base["coin_rule"] = None
    ec = rl._cfg_for_eval(base)
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    kw = dict(
        streak_pause_count=ec.get("streak_pause_count"),
        streak_pause_hours=ec.get("streak_pause_hours"),
        attempt_loss_stop=ec.get("attempt_loss_stop"),
        loss_size_step=ec.get("loss_size_step"),
        loss_size_min=ec.get("loss_size_min", 0.25),
        leader_recover_after=ec.get("leader_recover_after"),
        leader_recover_pct=ec.get("leader_recover_pct", 0.01),
    )
    if window == "back_unseen":
        meta = json.loads((ROOT / "race_tape_back.json").read_text(encoding="utf-8"))
        back_file = ROOT / meta["file"]
        if not back_file.exists():
            raise RuntimeError(f"back tape missing: {back_file}")
        core._WORKER_DATA = None
        rg.use_tape(back_file, meta["t0"], meta["days"])
        core.T = rg.T
        D = core._init_worker()
        D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
        timing = {c: {"wait_before_entry_min": int(gs.get("wait", 0))} for c in coins}
        ent, outs = core.get_outcomes(
            D, "thrust", base["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing=timing,
            coins=coins)
        unseen_days = int(meta["unseen_days"])
        states = []
        for day in range(unseen_days):
            states.append(core.simulate_contest_sequence(
                D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
                ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
                start_t=day * 1440, end_t=unseen_days * 1440, coins=coins,
                no_rotate=bool(ec.get("no_rotate", False)), **kw))
        agg = _back_summary(states)
        per_start = _per_start(states)
        tape = {"mode": "back", "file": meta["file"],
                "window": "2026-01-01..2026-08-12",
                "unseen_days": unseen_days,
                "overlap_excluded": True}
    elif window in ("learned", "tune"):
        D = core._init_worker()
        D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
        start_t = 0 if window == "learned" else 62 * 1440
        end_t = 62 * 1440 if window == "learned" else 92 * 1440
        timing = {c: {"wait_before_entry_min": int(gs.get("wait", 0))} for c in coins}
        ent, outs = core.get_outcomes(
            D, "thrust", base["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing=timing,
            coins=coins)
        st = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=start_t, end_t=end_t, coins=coins,
            no_rotate=bool(ec.get("no_rotate", False)), **kw)
        agg = _summary(st)
        per_start = []
        tape = {"mode": "front", "file": "race_bars.npz",
                "window": "days 0-61" if window == "learned" else "days 62-91",
                "start_minute": start_t, "end_minute": end_t}
    else:
        raise ValueError(f"unknown window: {window}")
    return {
        "format": "scout_group_contest_v1",
        "created_at": _now(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "tier": tier,
        "group": group,
        "window": window,
        "group_coins": coins,
        "setting": base,
        "group_setting": gs,
        "tape": tape,
        "read_days_92_122": False,
        "summary": agg,
        "aggregate": agg,
        "per_start": per_start,
        "results": {f"group_{group}": {"aggregate": agg, "per_start": per_start}},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    spec_path = Path(args.spec)
    if not spec_path.is_absolute():
        spec_path = ROOT / spec_path
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    t0 = time.time()
    doc = run_spec(spec)
    doc["elapsed_s"] = round(time.time() - t0, 2)
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out)
    s = doc["summary"]
    print(f"shard {spec.get('shard')} tier={doc['tier']} group={doc['group']} "
          f"window={doc['window']} wins={s['wins']} paths={s['paths']} "
          f"path_wr={s['path_win_rate']:.4f} trade_wr={s['trade_win_rate']:.4f} "
          f"trades={s['trades']} elapsed={doc['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
