"""Side-by-side split report for every listed setting and every tier."""
import copy
import json
import sys
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import race_split as sp


def _eval_one(args):
    label, idx, setting, tier = args
    try:
        L = sp._summary(sp.eval_setting(setting, tier, 0, sp.LEARN_END))
        U = sp._summary(sp.eval_setting(setting, tier, sp.LEARN_END, sp.TUNE_END))
        return label, idx, tier, {"learned": L, "unseen": U}
    except Exception as e:
        return label, idx, tier, {"error": f"{type(e).__name__}: {e}"}


def main():
    t0 = time.time()
    tune = json.loads((ROOT / "split_tune_result.json").read_text(encoding="utf-8"))
    cache_path = ROOT / "split_tune_cache_tune91.json"
    if not cache_path.exists():
        cache_path = ROOT / "split_tune_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    active_before = tune["active_before"]
    best = tune["best_candidate"]
    settings = []
    def add(label, setting):
        if setting is None:
            return
        if any(json.dumps(x["setting"], sort_keys=True) == json.dumps(setting, sort_keys=True)
               for x in settings):
            return
        settings.append({"label": label, "setting": copy.deepcopy(setting)})

    add("baseline_current", active_before)
    # baseline with the two new rules only
    s = copy.deepcopy(active_before); s["no_rotate"] = True
    s["coin_rule"] = "learned_leader"
    add("baseline_new_rules", s)
    add("best_unseen", best)
    # high unseen win-rate candidate from cache
    high = None; high_wr = -1.0
    for k, entry in cache.items():
        r = entry.get("result") or {}
        U = r.get("unseen") or {}
        if U.get("wins", 0) > 0 and float(U.get("win_rate") or 0) > high_wr:
            high_wr = float(U.get("win_rate") or 0); high = entry.get("setting")
    add("highest_unseen_win_rate", high)
    # other top candidates from the tuner
    for i, row in enumerate(tune.get("top", [])):
        s = row["setting"]
        if s == best:
            continue
        tag = f"cand_{i}_{s.get('risk_mode')}_g{s.get('goal')}_st{s.get('stop')}_h{s.get('hold')}"
        add(tag, s)
    # limit to 8 settings for a compact report
    settings = settings[:8]
    tiers = list(sp.TIERS)
    tasks = []
    for idx, row in enumerate(settings):
        for t in tiers:
            tasks.append((row["label"], idx, row["setting"], t))
    out_by = {}
    with ProcessPoolExecutor(max_workers=8) as ex:
        for label, idx, tier, res in ex.map(_eval_one, tasks):
            out_by[(idx, tier)] = res
    doc = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tape": {"bars_days": 123, "learned_days": "0-61 (minutes 0..89280)",
                 "tune_days": "62-91 (minutes 89280..132480)",
                 "holdout_days": "92-122 (scored only, never used to choose)"},
        "candidate_rule": "tune window 62-91 must pass: wins > 0 at +12% before floor",
        "settings": [],
    }
    lines = []
    for idx, row in enumerate(settings):
        item = {"label": row["label"], "setting": row["setting"], "tiers": {}}
        for t in tiers:
            item["tiers"][t] = out_by[(idx, t)]
        doc["settings"].append(item)
        lines.append(f"\n=== {row['label']} ===")
        lines.append(json.dumps(row["setting"], sort_keys=True))
        lines.append(f"{'tier':>5} {'learned wins/att':>17} {'L wr':>6} {'L best':>9} {'L worstW':>9} "
                     f"{'unseen wins/att':>17} {'U wr':>6} {'U best':>9} {'U worstW':>9} {'U worstAll':>10}")
        for t in tiers:
            r = item["tiers"][t]
            if "error" in r:
                lines.append(f"{t:>5} ERROR {r['error']}")
                continue
            L, U = r["learned"], r["unseen"]
            lines.append(f"{t:>5} {str(L['wins'])+'/'+str(L['attempts']):>17} "
                         f"{L['win_rate']:>6.3f} {str(L['best_days']):>9} {str(L['worst_winning_path']):>9} "
                         f"{str(U['wins'])+'/'+str(U['attempts']):>17} {U['win_rate']:>6.3f} "
                         f"{str(U['best_days']):>9} {str(U['worst_winning_path']):>9} {str(U['worst_bal_all']):>10}")
    (ROOT / "split_results.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    txt = "\n".join(lines)
    (ROOT / "split_report.txt").write_text(txt + "\n", encoding="utf-8")
    print(txt)
    print(f"\nwrote split_results.json / split_report.txt in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
