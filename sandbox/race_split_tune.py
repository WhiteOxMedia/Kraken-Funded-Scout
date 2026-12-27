"""Split-tape tier-1 tuner.

Learn = days 0-61. Tune = days 62-91. Holdout = days 92-122.
Every candidate is scored on learn and tune only. A setting is a candidate
only when it passes (reaches +12% before $970) on the TUNE window. The
holdout days 92-122 are never read by this tuner.
"""
import argparse
import copy
import json
import multiprocessing as mp
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_split as sp

# New cache name because the old cache was scored on days 62-122 and includes
# the holdout days. The old cache is kept on disk, but never used for tuning.
CACHE = ROOT / "split_tune_cache_tune91.json"
OUT = ROOT / "split_tune_result.json"


def _task(item):
    key, setting = item
    try:
        return key, setting, sp.split_setting(setting, "1k")
    except Exception as e:
        return key, setting, {"error": f"{type(e).__name__}: {e}"}


def _key(s):
    return json.dumps(s, sort_keys=True, separators=(",", ":"))


def candidate_ok(res):
    """Overwatch candidate rule: must pass on the unseen half."""
    return bool(isinstance(res, dict) and
                (res.get("unseen") or {}).get("wins", 0) > 0)


def rank_key(item):
    s = item[1]; r = item[2]
    if "learned" not in r:
        return (-1,)
    L, U = r["learned"], r["unseen"]
    if not candidate_ok(r):
        return (0, 0, 0, 0, 1e9, 0, 1e9)
    wr = float(U.get("win_rate") or 0.0)
    best = U.get("best_days")
    first = U.get("first_win_attempt")
    ww = U.get("worst_winning_path")
    return (1,
            1 if wr > 0.75 else 0,
            1 if L.get("wins", 0) > 0 else 0,
            -(float(best) if best is not None else 1e9),
            wr,
            -float(first if first is not None else 1e9),
            unsorted_tie(s, ww))


def unsorted_tie(s, ww):
    # Higher worst winning balance is better; negative for ascending sort.
    return -float(ww if ww is not None else -1e9)


def broad_candidates(active):
    out = [copy.deepcopy(active)]
    goals = [0.003, 0.004, 0.005, 0.006, 0.008, 0.010]
    stops = [0.0055, 0.0075, 0.010, 0.014, 0.019]
    risks = [("dollar", 20.0), ("percent", 0.02), ("percent", 0.01),
             ("last_shot", 0.5), ("cushion", 0.25)]
    holds = [60, 120, 180, 240, 1440]
    for stop in stops:
        for g in goals:
            for rm, rv in risks:
                for hold in holds:
                    s = copy.deepcopy(active)
                    s.update(risk_mode=rm, risk_value=rv, stop=stop, goal=g,
                             partial="half1", ladder="trail2", gate="btc_trend",
                             hold=hold, no_rotate=True, coin_rule="learned_leader")
                    out.append(s)
    # Also test the active setting with the two new rules on and off.
    for nr in (False, True):
        for cr in (None, "learned_leader"):
            s = copy.deepcopy(active); s["no_rotate"] = nr
            if cr:
                s["coin_rule"] = cr
            else:
                s.pop("coin_rule", None)
            out.append(s)
    return out


def cycle_candidates(active, cache):
    out = [copy.deepcopy(active)]
    # neighbours of active (parameter changes)
    for field, vals in [
        ("goal", [0.003, 0.004, 0.005, 0.006, 0.008, 0.01, 0.015, 0.02]),
        ("stop", [0.0028, 0.004, 0.0055, 0.0075, 0.01, 0.014, 0.019]),
        ("hold", [30, 60, 120, 180, 240, 1440]),
        ("partial", ["none", "half1", "half2", "half3"]),
        ("ladder", ["none", "trail2", "2step", "3step"]),
    ]:
        for v in vals:
            s = copy.deepcopy(active); s[field] = v
            out.append(s)
    for rm, rv in [("dollar", 20.0), ("percent", 0.02), ("percent", 0.01),
                   ("last_shot", 0.5), ("cushion", 0.25), ("cushion", 0.4)]:
        s = copy.deepcopy(active); s["risk_mode"] = rm; s["risk_value"] = rv
        out.append(s)
    for nr in (False, True):
        for cr in (None, "learned_leader"):
            s = copy.deepcopy(active); s["no_rotate"] = nr
            if cr:
                s["coin_rule"] = cr
            else:
                s.pop("coin_rule", None)
            out.append(s)
    # Include cached candidates that pass unseen with >75% win rate.
    for k, entry in cache.items():
        r = entry.get("result") or {}
        if candidate_ok(r) and float((r.get("unseen") or {}).get("win_rate") or 0) > 0.75:
            out.append(entry["setting"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["broad", "cycle"], default="cycle")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-new", type=int, default=80)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    t0 = time.time()
    cfg = json.loads((ROOT / "racer_config.json").read_text(encoding="utf-8"))
    active = cfg.get("active_setting") or {}
    cache = {}
    if CACHE.exists():
        try:
            cache = json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            cache = {}
    if not isinstance(cache, dict):
        cache = {}
    cands = broad_candidates(active) if args.mode == "broad" else cycle_candidates(active, cache)
    todo = {}
    for s in cands:
        k = _key(s)
        if k not in cache:
            todo[k] = s
    items = list(todo.items())
    if args.mode == "cycle" and len(items) > args.max_new:
        # Keep active and new-rule/neighbour trials first.
        items = items[:args.max_new]
    new_result = {}
    if items:
        if len(items) == 1 or args.workers <= 1:
            it = map(_task, items)
            for k, s, r in it:
                new_result[k] = r
        else:
            with mp.Pool(min(args.workers, len(items))) as pool:
                for k, s, r in pool.imap_unordered(_task, items, chunksize=1):
                    new_result[k] = r
        for k, s in items:
            if k in new_result:
                cache[k] = {"setting": s, "result": new_result[k]}
        tmp = CACHE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cache, indent=2), encoding="utf-8")
        tmp.replace(CACHE)
    # collect top candidates from cache (active + all cached)
    entries = []
    for k, entry in cache.items():
        s = entry.get("setting") or {}
        r = entry.get("result") or {}
        if "learned" not in r:
            continue
        entries.append((s, r))
    entries.sort(key=lambda x: rank_key(("", x[0], x[1])), reverse=True)
    active_key = _key(active)
    active_entry = cache.get(active_key) or {}
    best = None
    if entries:
        # choose the best candidate that passes unseen (and learned when possible)
        valid = [x for x in entries if candidate_ok(x[1])]
        learned_valid = [x for x in valid if x[1]["learned"].get("wins", 0) > 0]
        if learned_valid:
            valid = learned_valid
        valid.sort(key=lambda x: rank_key(("", x[0], x[1])), reverse=True)
        if valid:
            best = {"setting": valid[0][0], "split": valid[0][1]}
    top = []
    for s, r in entries:
        if not candidate_ok(r):
            continue
        top.append({"setting": s, "learned": r["learned"], "unseen": r["unseen"]})
    seen = set(); top_unique = []
    for row in top:
        k = _key(row["setting"])
        if k in seen:
            continue
        seen.add(k); top_unique.append(row)
    res = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": args.mode,
        "tape_split": {"learned_days": "0-61", "tune_days": "62-91",
                       "holdout_days": "92-122",
                       "learned_minutes": [0, sp.LEARN_END],
                       "tune_minutes": [sp.LEARN_END, sp.TUNE_END],
                       "holdout_minutes": [sp.HOLDOUT_START, None]},
        "candidate_rule": "candidate only if tune window 62-91 passes: wins > 0 at +12% before floor; holdout 92-122 is never used to choose",
        "active_before": active,
        "active_split": active_entry.get("result") if active_entry else None,
        "checked_now": len(items),
        "cache_size": len(cache),
        "unseen_pass_count": len([x for x in entries if candidate_ok(x[1])]),
        "unseen_pass_wr75_count": len([x for x in entries if candidate_ok(x[1]) and
                                       float(x[1]["unseen"].get("win_rate") or 0) > 0.75]),
        "best_candidate": best["setting"] if best else None,
        "best_split": best["split"] if best else None,
        "top": top_unique[:12],
        "elapsed_s": round(time.time() - t0, 2),
    }
    Path(args.out).write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"split_tune {args.mode}: new={len(items)} cache={len(cache)} "
          f"unseen_pass={res['unseen_pass_count']} wr75={res['unseen_pass_wr75_count']} "
          f"elapsed={res['elapsed_s']}s")
    if best:
        L, U = best["split"]["learned"], best["split"]["unseen"]
        print("BEST tier1 learned: "
              f"wins={L['wins']}/{L['attempts']} wr={L['win_rate']} best={L['best_days']} "
              f"worstW={L['worst_winning_path']}")
        print("BEST tier1 unseen:  "
              f"wins={U['wins']}/{U['attempts']} wr={U['win_rate']} best={U['best_days']} "
              f"worstW={U['worst_winning_path']} worstA={U['worst_bal_all']}")
        print("setting:", json.dumps(best["setting"], sort_keys=True))


if __name__ == "__main__":
    main()
