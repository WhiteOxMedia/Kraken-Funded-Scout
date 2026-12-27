"""Shuffled control for passing rows: same entry count per coin and day,
random entry minute inside that day, same exit/risk/gate rule."""
import json
import math
from pathlib import Path
import numpy as np

import race_grid as rg
import race_grid_core as core

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "race_grid_results.jsonl"
OUT = ROOT / "race_grid_control.jsonl"


def _decode_from_row(r):
    return dict(
        row_index=r.get("row_index"), family=r["family"], params=r["params"],
        push_usd=r["push_usd"], goal=r["goal"], stop_idx=r["stop_idx"],
        stop=r["stop"], trail=r["trail"], hold=r["hold"],
        partial=r["partial"], partial_plan=(r.get("partial_plan") or None),
        ladder=r["ladder"], ladder_plan=(r.get("ladder_plan") or []),
        risk_mode=r["risk_mode"], risk_value=r["risk_value"],
        gate=r["gate"], floor_lock=r["floor_lock"])


def shuffle_entries(D, entries, seed):
    rng = np.random.default_rng(seed)
    out = {}
    for c in rg.COINS:
        e = entries[c]
        n = len(e["t"])
        if n == 0:
            out[c] = e
            continue
        t_new = np.empty(n, dtype=np.int64)
        # keep the same count per UTC day, draw random minutes in that day
        for day in np.unique(e["t"] // 1440):
            idx = np.where((e["t"] // 1440) == day)[0]
            t_new[idx] = rng.integers(int(day) * 1440, int(day) * 1440 + 1440, size=len(idx))
        t_new = np.clip(t_new, 0, rg.T - 1)
        order = np.argsort(t_new)
        t_new = t_new[order]
        b = D.bars[c]
        arr = dict(t=t_new, px=b["O"][t_new].astype(np.float64))
        arr["depth"] = np.array([D.avg15[c][k] >= rg.TIERS["1k"]["depth"] for k in t_new], dtype=bool)
        arr["vol"] = np.array([b["V"][k] > D.volmed20[c][k] for k in t_new], dtype=bool)
        arr["loud"] = np.array([((k % 1440) // 60) in D.loud_hours for k in t_new], dtype=bool)
        arr["spread"] = np.full(len(t_new), D.spread_ok[c], dtype=bool)
        prev = np.where(t_new >= 60, b["C"][np.maximum(t_new - 60, 0)], b["O"][0])
        arr["chase"] = (b["C"][t_new] / prev - 1.0) <= 0.02
        arr["session"] = np.array([12 <= ((k % 1440) // 60) < 16 for k in t_new], dtype=bool)
        out[c] = arr
    return out


def main():
    meta = None
    rows = []
    for line in SRC.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("type") == "meta":
            meta = r
        elif sum(r.get(f"tier_{t}", {}).get("pass_n", 0) for t in ("1k", "10k", "25k", "100k")) > 0:
            rows.append(r)
    rows.sort(key=lambda r: -sum(r.get(f"tier_{t}", {}).get("pass_n", 0)
                                 for t in ("1k", "10k", "25k", "100k")))
    pick = rows[:5]
    D = core._init_worker()
    out = []
    for r in pick:
        cfg = _decode_from_row(r)
        rec = {"row_index": r.get("row_index"), "rule": cfg, "real": {}, "shuffle": []}
        for t in ("1k", "10k", "25k", "100k"):
            tr = r.get(f"tier_{t}", {})
            rec["real"][t] = {"pass_n": tr.get("pass_n", 0),
                              "pass_rate": tr.get("pass_rate", 0.0)}
        for rep in range(2):
            seed = 12345 + int(r.get("row_index", 0)) + rep * 997
            res_tier = {}
            for t in ("1k", "10k", "25k", "100k"):
                ent0 = core.get_entries(D, cfg["family"], cfg["params"], t, cfg["push_usd"])
                ent_sh = shuffle_entries(D, ent0, seed)
                plan = list(cfg["ladder_plan"] or []) + list(cfg["partial_plan"] or [])
                outs = core.build_outcomes(D, ent_sh, cfg["goal"], cfg["trail"],
                                           cfg["hold"], plan,
                                           only_si=(cfg["stop_idx"] if cfg["risk_mode"] in ("dollar", "percent") else None))
                st = core.simulate_tier(D, ent_sh, outs, t, cfg["risk_mode"],
                                        cfg["risk_value"], cfg["stop_idx"], cfg["gate"],
                                        cfg["floor_lock"], cfg["goal"])
                res_tier[t] = {"pass_n": st["pass_n"], "pass_rate": st["pass_rate"],
                               "median_days": st["median_days"], "best_days": st["best_days"],
                               "worst_bal": st["worst_bal"]}
            rec["shuffle"].append(res_tier)
        out.append(rec)
        print("control row", r.get("row_index"), r.get("family"),
              "real", {t: rec["real"][t]["pass_n"] for t in rec["real"]},
              "shuffled", [{t: x[t]["pass_n"] for t in x} for x in rec["shuffle"]],
              flush=True)
    OUT.write_text("\n".join(json.dumps(x) for x in out) + "\n", encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
