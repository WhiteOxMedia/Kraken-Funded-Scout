"""Learn the front-tape leader coin (days 0-61 only) for each candidate.

Candidates with coin_rule='learned_leader' need their leader chosen from the
front learned days only, never from the unseen back tape.  Runs one process
per tier with the simulator outcome cache, using raw entry timing (None) like
race_split.learned_leader / race_back_score.py.

Writes calibration_leaders.json.  Never writes racer_config.json.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import calibration_eval as ce
import race_grid as rg
import race_grid_core as core
import racer_learn as rl


def _tier_task(args):
    tier, cands = args
    ce.switch_tape("front")
    D = core._init_worker()
    D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    leaders = {}
    t0 = time.time()
    for cand in cands:
        s = cand["setting"]
        if s.get("coin_rule") != "learned_leader":
            continue
        ec = rl._cfg_for_eval(s)
        only_si = ec["stop_idx"] if ec["risk_mode"] in ("dollar", "percent") else None
        ent, outs = core.get_outcomes(
            D, ec["family"], ec["params"], tier, ec["push_usd"], ec["goal"],
            ec["trail"], ec["hold"], ec["partial"], ec["partial_plan"],
            ec["ladder"], ec["ladder_plan"], only_si=only_si, timing=None)
        si = ec["stop_idx"]
        best = None
        nets = {}
        for c in rg.COINS:
            e = ent[c]; o = outs[c]
            net = 0.0; n = 0
            for i in range(len(e["t"])):
                t = int(e["t"][i])
                if t < 0 or t >= 62 * 1440:
                    continue
                if not core._gate_ok(D, ent, c, i, ec["gate"],
                                     rg.TIERS[tier]["slot"], ec["goal"], D.cost[c]):
                    continue
                net += float(o["exit_gross"][i, si]) - D.cost[c]
                n += 1
            nets[c] = {"net": round(net, 4), "trades": n}
        ranked = sorted(((v["net"], c, v["trades"]) for c, v in nets.items()
                         if v["trades"] > 0), reverse=True)
        if ranked:
            best = ranked[0][1]
        leaders[str(cand["id"])] = {"leader": best, "nets": nets}
    return tier, leaders, round(time.time() - t0, 2)


def main():
    doc = json.loads((ROOT / "calibration_candidates.json").read_text(encoding="utf-8"))
    cands = doc["candidates"]
    ll = [c for c in cands if c["setting"].get("coin_rule") == "learned_leader"]
    print(f"candidates={len(cands)} learned_leader={len(ll)}", flush=True)
    result = {"tiers": {}, "leader_by_candidate": {}, "elapsed_s": 0.0}
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_tier_task, (tier, ll)) for tier in ce.TIERS]
        for fut in futs:
            tier, leaders, elapsed = fut.result()
            result["tiers"][tier] = {cid: v["leader"] for cid, v in leaders.items()}
            for cid, v in leaders.items():
                result["leader_by_candidate"].setdefault(cid, {})[tier] = v["leader"]
            print(f"tier {tier} done {elapsed}s", flush=True)
    result["elapsed_s"] = round(time.time() - t0, 2)
    p = ROOT / "calibration_leaders.json"
    p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {p} in {result['elapsed_s']}s")


if __name__ == "__main__":
    main()
