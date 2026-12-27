"""Unseen-start robustness test for one contest setting.

Each start day is a fresh contest. The default starts are days 62-91 (30
starts), and each contest runs from its start to the end of the tape. The
script tests:

  learned_leader  the coin with the best net on the full learned half
  recent_leader   the coin with the best net on the newest learned days
  random_control  one random coin per start, drawn from all 13 coins
  all_coins       every coin on every start, for the full distribution

The output is JSON and a short text table. This script does not write the
active setting. It only measures.
"""
import argparse
import json
import random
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
import race_split as sp


def now():
    return datetime.now(timezone.utc).isoformat()


def parse_starts(text):
    if isinstance(text, (list, tuple)):
        return sorted({int(x) for x in text})
    out = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return sorted(set(out))


def load_setting(text):
    if isinstance(text, dict):
        return text
    if not text:
        cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
        return cfg.get("active_setting")
    p = Path(text)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return json.loads(text)


def _summary(start_day, end_day, coin, st):
    win_days = list(st.get("win_days") or [])
    loss_days = list(st.get("loss_days") or [])
    trades = int(st.get("trades") or 0)
    trade_wins = int(st.get("wins_trades") or 0)
    trade_losses = int(st.get("losses_trades") or 0)
    return {
        "start_day": int(start_day),
        "end_day": int(end_day),
        "coin": coin,
        "wins": int(st.get("wins") or 0),
        "losses": int(st.get("losses") or 0),
        "attempts": int(st.get("attempts") or 0),
        "unfinished": bool(st.get("unfinished")),
        "win_days": win_days,
        "loss_days": loss_days,
        "best_days": st.get("best_days"),
        "median_days": st.get("median_days"),
        "mean_days": round(statistics.mean(win_days), 4) if win_days else None,
        "worst_bal": st.get("worst_bal"),
        "worst_winning_path": st.get("worst_winning_path"),
        "trades": trades,
        "trade_wins": trade_wins,
        "trade_losses": trade_losses,
        "win_rate": round(trade_wins / trades, 4) if trades else 0.0,
        "path_win_rate": round((st.get("wins") or 0) / max(1, st.get("attempts") or 0), 4),
        "floor_hits": int(st.get("losses") or 0),
    }


def _aggregate(rows):
    rows = [r for r in rows if r]
    wins = sum(r["wins"] for r in rows)
    losses = sum(r["losses"] for r in rows)
    attempts = sum(r["attempts"] for r in rows)
    trades = sum(r["trades"] for r in rows)
    trade_wins = sum(r["trade_wins"] for r in rows)
    trade_losses = sum(r["trade_losses"] for r in rows)
    win_days = [d for r in rows for d in r["win_days"]]
    worst = [r["worst_bal"] for r in rows if r["worst_bal"] is not None]
    worst_win = [r["worst_winning_path"] for r in rows
                 if r["worst_winning_path"] is not None]
    return {
        "starts": len(rows),
        "attempts": attempts,
        "paths": attempts,
        "wins": wins,
        "losses": losses,
        "floor_hits": losses,
        "unfinished": sum(1 for r in rows if r["unfinished"]),
        "trades": trades,
        "trade_wins": trade_wins,
        "trade_losses": trade_losses,
        "win_rate": round(trade_wins / trades, 4) if trades else 0.0,
        "path_win_rate": round(wins / attempts, 4) if attempts else 0.0,
        "days_per_win_mean": round(statistics.mean(win_days), 4) if win_days else None,
        "days_per_win_median": round(statistics.median(win_days), 4) if win_days else None,
        "days_per_win_best": round(min(win_days), 4) if win_days else None,
        "worst_bal": round(min(worst), 2) if worst else None,
        "worst_winning_path": round(min(worst_win), 2) if worst_win else None,
    }


def _run_coin(D, ent, outs, ec, tier, starts, coin, window_days):
    rows = []
    for day in starts:
        start_t = int(day) * 1440
        end_t = None
        if window_days and int(window_days) > 0:
            end_t = min(rg.T, (int(day) + int(window_days)) * 1440)
        st = core.simulate_contest_sequence(
            D, ent, outs, tier, ec["risk_mode"], ec["risk_value"],
            ec["stop_idx"], ec["gate"], ec["floor_lock"], ec["goal"],
            start_t=start_t, end_t=end_t, coins=[coin],
            no_rotate=bool(ec.get("no_rotate", False)))
        end_day = int(day) + int(window_days) if window_days else 123
        rows.append(_summary(day, min(123, end_day), coin, st))
    return {"coin": coin, "aggregate": _aggregate(rows), "per_start": rows}


def _run_all(D, ent, outs, ec, tier, starts, window_days, seed):
    by_coin = {}
    for coin in rg.COINS:
        by_coin[coin] = _run_coin(D, ent, outs, ec, tier, starts, coin, window_days)
    # One random coin per start, deterministic for repeatability.
    rng = random.Random(int(seed))
    random_rows = []
    for day in starts:
        coin = rng.choice(list(rg.COINS))
        src = by_coin[coin]["per_start"]
        row = next((r for r in src if r["start_day"] == day), None)
        if row:
            random_rows.append(dict(row))
    return {
        "all_coins": {c: by_coin[c]["aggregate"] for c in rg.COINS},
        "per_coin_starts": {c: by_coin[c]["per_start"] for c in rg.COINS},
        "random_control": {
            "aggregate": _aggregate(random_rows),
            "per_start": random_rows,
            "seed": int(seed),
        },
    }


def _rank_coin(all_coins, coin):
    vals = sorted(all_coins.items(),
                  key=lambda kv: (kv[1]["wins"], kv[1]["win_rate"]), reverse=True)
    for i, (c, _) in enumerate(vals, 1):
        if c == coin:
            return i, vals
    return None, vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--setting", default=None, help="JSON or path; default active")
    ap.add_argument("--tier", default="1k")
    ap.add_argument("--starts", default="62-91")
    ap.add_argument("--window-days", type=int, default=0,
                    help="0 = run each start to the end of the tape")
    ap.add_argument("--mode", default="full",
                    choices=("full", "leader", "random", "recent", "all"))
    ap.add_argument("--recent-days", type=int, default=14)
    ap.add_argument("--seed", type=int, default=20261215)
    ap.add_argument("--spec", default=None, help="worker spec JSON")
    ap.add_argument("--out", default="unseen_offsets_result.json")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()

    spec = {}
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        args.setting = spec.get("setting", args.setting)
        args.tier = spec.get("tier", args.tier)
        args.starts = spec.get("starts", args.starts)
        args.window_days = int(spec.get("window_days", args.window_days))
        args.mode = spec.get("mode", args.mode)
        args.recent_days = int(spec.get("recent_days", args.recent_days))
        args.seed = int(spec.get("seed", args.seed))
        args.out = spec.get("out", args.out)

    setting = load_setting(args.setting)
    if not setting:
        raise SystemExit("no setting")
    starts = parse_starts(args.starts)
    if len(starts) < 1:
        raise SystemExit("no starts")
    tier = args.tier
    ec = rl._cfg_for_eval(setting)
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
    ent, outs = core.get_outcomes(
        D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
        ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
        ec["ladder"], ec["ladder_plan"], only_si=only_si, timing="auto")

    full_leader, _ = sp.learned_leader(setting, tier)
    recent_start = max(0, sp.LEARN_END - int(args.recent_days) * 1440)
    recent_leader, _ = sp.learned_leader(setting, tier, recent_start, sp.LEARN_END)

    t0 = time.time()
    out = {
        "format": "scout_contest_result_v1",
        "created_at": now(),
        "job_id": spec.get("job_id"),
        "shard": spec.get("shard"),
        "tier": tier,
        "setting": setting,
        "starts": starts,
        "window_days": int(args.window_days),
        "seed": int(args.seed),
        "full_leader": full_leader,
        "recent_leader": recent_leader,
        "recent_days": int(args.recent_days),
        "mode": args.mode,
        "results": {},
    }

    if args.mode in ("full", "leader"):
        out["results"]["learned_leader"] = _run_coin(
            D, ent, outs, ec, tier, starts, full_leader, args.window_days)
    if args.mode in ("full", "recent"):
        out["results"]["recent_leader"] = _run_coin(
            D, ent, outs, ec, tier, starts, recent_leader, args.window_days)
    if args.mode in ("full", "random", "all"):
        allres = _run_all(D, ent, outs, ec, tier, starts,
                          args.window_days, args.seed)
        out["results"]["random_control"] = allres["random_control"]
        out["results"]["all_coins"] = allres["all_coins"]
        out["per_coin_starts"] = allres["per_coin_starts"]

    # Verdict: compare the learned leader with the random control and the
    # full coin field. This is a measurement, not a promotion.
    verdict = {}
    leader = (out["results"].get("learned_leader") or {}).get("aggregate")
    rand = (out["results"].get("random_control") or {}).get("aggregate")
    all_coins = out["results"].get("all_coins") or {}
    if leader and rand:
        rank, ranked = _rank_coin(all_coins, full_leader) if all_coins else (None, [])
        verdict = {
            "leader": full_leader,
            "leader_path_wins": leader["wins"],
            "random_path_wins": rand["wins"],
            "leader_path_win_rate": leader["path_win_rate"],
            "random_path_win_rate": rand["path_win_rate"],
            "leader_floor_hits": leader["floor_hits"],
            "random_floor_hits": rand["floor_hits"],
            "leader_trade_win_rate": leader["win_rate"],
            "random_trade_win_rate": rand["win_rate"],
            "leader_rank_by_wins": rank,
            "coin_count": len(all_coins) or len(rg.COINS),
            "leader_beats_random": bool(
                leader["wins"] > rand["wins"] and
                leader["win_rate"] >= rand["win_rate"]),
            "leader_is_top3": bool(rank is not None and rank <= 3),
            "passes_75_trade_win_rate": bool(leader["win_rate"] > 0.75 and leader["wins"] > 0),
            "promote": False,
            "note": "No promotion. The active setting is unchanged.",
        }
    out["verdict"] = verdict
    out["elapsed_s"] = round(time.time() - t0, 2)

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")

    lines = []
    lines.append(f"tier {tier}  starts {starts[0]}-{starts[-1]}  n={len(starts)}  "
                 f"window_days={args.window_days or 'to end of tape'}")
    lines.append(f"full learned leader: {full_leader}  recent {args.recent_days}d leader: {recent_leader}")
    lines.append(f"{'run':<18} {'paths':>6} {'wins':>5} {'loss':>5} {'floor':>5} "
                 f"{'trade wr':>8} {'path wr':>8} {'days/win':>9}")
    for name in ("learned_leader", "recent_leader", "random_control"):
        r = out["results"].get(name)
        if not r:
            continue
        a = r["aggregate"]
        lines.append(f"{name:<18} {a['paths']:>6} {a['wins']:>5} {a['losses']:>5} "
                     f"{a['floor_hits']:>5} {a['win_rate']:>8.3f} "
                     f"{a['path_win_rate']:>8.3f} {str(a['days_per_win_mean']):>9}")
    if all_coins:
        lines.append("all-coin path wins / trade win rate:")
        for c, a in sorted(all_coins.items(), key=lambda kv: kv[1]["wins"], reverse=True):
            lines.append(f"  {c:<8} paths {a['paths']:>3} wins {a['wins']:>3} "
                         f"floor {a['floor_hits']:>3} trade_wr {a['win_rate']:.3f}")
    lead_rows = (out["results"].get("learned_leader") or {}).get("per_start") or []
    rand_rows = (out["results"].get("random_control") or {}).get("per_start") or []
    if lead_rows:
        rmap = {r["start_day"]: r for r in rand_rows}
        lines.append("per-start: start leader_w/l/floor random_w/l/floor")
        for r in lead_rows:
            rr = rmap.get(r["start_day"], {})
            lines.append(f"  {r['start_day']:>3}  {r['wins']}/{r['losses']}/{r['floor_hits']}  "
                         f"{rr.get('wins', 0)}/{rr.get('losses', 0)}/{rr.get('floor_hits', 0)}")
    if verdict:
        lines.append("verdict: " + json.dumps(verdict, sort_keys=True))
    txt = "\n".join(lines) + "\n"
    (ROOT / "unseen_offsets_report.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print(f"wrote {out_path} in {out['elapsed_s']}s")


if __name__ == "__main__":
    main()
