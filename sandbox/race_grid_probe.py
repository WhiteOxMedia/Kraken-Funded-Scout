import time
import race_grid_core as core
from race_grid import Data

if __name__ == "__main__":
    D = Data()
    base = dict(row_index=-1, entry_id=-1, family="trend_pullback",
                params=dict(ema=20, pull=0.004, l15=16), push_usd=0.10,
                stop_idx=3, stop=0.004, trail=None, hold=240,
                partial=None, partial_plan=None, ladder="none", ladder_plan=[],
                risk_mode="dollar", risk_value=10.0, gate="none", floor_lock="owner")
    for goal in (0.01, 0.015):
        cfg = dict(base, goal=goal)
        out = core.eval_row(D, cfg)
        print("trend goal", goal, "elapsed", round(out["elapsed_s"],2),
              [(t, out[f"tier_{t}"]["pass_n"], out[f"tier_{t}"]["best_days"], out[f"tier_{t}"]["worst_bal"]) for t in ("1k","10k","25k","100k")], flush=True)
        D.sig_cache.clear(); D.entry_cache.clear(); D.out_cache.clear()
    t0 = time.time()
    ent = core.get_entries(D, "thrust", dict(mins=1, mv=0.002), "1k", 0.10)
    print("thrust raw entries", sum(len(ent[c]["t"]) for c in ent), "gen", round(time.time()-t0,2), flush=True)
