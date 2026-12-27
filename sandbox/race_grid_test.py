import time, json
import race_grid_core as core
from race_grid import Data

if __name__ == "__main__":
    D = Data()
    cfg = dict(row_index=-1, entry_id=-1, family="trend_pullback",
               params=dict(ema=20, pull=0.004, l15=16), push_usd=0.10,
               goal=0.03, stop_idx=6, stop=0.01, trail=None, hold=1440,
               partial=None, partial_plan=None, ladder="none", ladder_plan=[],
               risk_mode="cushion", risk_value=0.25, gate="none",
               floor_lock="owner")
    t0 = time.time()
    ent = core.get_entries(D, cfg["family"], cfg["params"], "1k", cfg["push_usd"])
    n = sum(len(ent[c]["t"]) for c in ent)
    print("entries all coins:", n, "time", time.time() - t0, flush=True)
    out = core.eval_row(D, cfg)
    print(json.dumps({k: v for k, v in out.items() if k.startswith("tier_")}, indent=2))
    print("elapsed", out["elapsed_s"])
