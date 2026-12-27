"""Combined winning stack ablation — 2026-12-27 (PAPER ONLY).

On top of sandbox/ablation_7_guards_20261227.py, all Anthony-approved winning
changes together:
  guard advisory 10% min size, 0.9% drawdown from PEAK, 4h pause, 0.5x probe;
  overnight no-buy ON 20:00-24:00 America/Denver;
  unfilled pick expiry 6h;
  racer cooldown 60 min;
  30-minute exit-check wait OFF;
  worth floor OFF.
Tested at three scanner push thresholds: 0%, 0.05%, 0.10%.
Same tape, Policy A, tiers $1k/$10k/$25k ($100k INSUFFICIENT_SAMPLE),
starts67 and starts134, H1/H2 halves. All-as-live baseline shown alongside.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))

import ablation_7_guards_20261227 as abl

OUT_JSON = ROOT / "ablation_combined_stack_20261227.json"
OUT_MD = ROOT / "ABLATION_COMBINED_STACK_20261227.md"
BASE_JSON = ROOT / "ablation_7_guards_20261227.json"


def main():
    man, ctx = abl.cls.load_ctx()
    ctx["_man"] = man
    doc = json.loads(abl.STAGE_JSON.read_text(encoding="utf-8"))
    picks = abl._pick_best_per_tier(doc)
    tab = abl.st.load_tab(man)
    grids = {"starts67": abl.cls.starts_for(ctx["N"], 2, 0),
             "starts134": abl.cls.starts_for(ctx["N"], 1, 0)}
    N = int(ctx["N"])
    half = N / 2.0
    records = []
    stack_base = {
        "overnight": "20-24", "expiry_h": 6.0, "worth": 0.0,
        "exit_wait": 0, "exit_stop_delayed": False,
        "guard": {"mode": "advisory", "dd": 0.9, "pause_h": 4.0, "clear_rec": False},
    }
    pushes = (0.0, 0.05, 0.10)
    for tier_key in abl.TIERS:
        rec, best = picks[tier_key]
        P = float(rec["principal"])
        cs = rec["contest_setting"]
        ev_sc = abl._events_scanner(tab, cs, ctx)
        ev_rc = abl._events_racer(tab, ctx)
        cfg_c = {"goal": float(cs["exit"]["goal"]), "stop": float(cs["exit"]["stop"]),
                 "hold_min": int(cs["exit"]["hold_min"]),
                 "hour_start": int(cs["filters"].get("hour_start", 0)),
                 "hour_len": int(cs["filters"].get("hour_len", 24)),
                 "cooldown_min": int(cs["filters"].get("cooldown_min", 0))}
        cfg_f = {"goal": float(best["goal"]), "stop": float(best["stop"]),
                 "hold_min": int(best["hold_min"]),
                 "hour_start": int(best["hour_start"]), "hour_len": int(best["hour_len"]),
                 "cooldown_min": int(best["cooldown_min"])}
        cfg_r = {"goal": abl.RACER["goal"], "stop": abl.RACER["stop"],
                 "hold_min": abl.RACER["hold_min"], "hour_start": 0, "hour_len": 24,
                 "cooldown_min": 14}
        slice_frac = float(best["slice"])
        depth = ctx["depth_arr"]
        for push in pushes:
            sw = abl.merge_switches(stack_base, {"push_pct": push})
            ctr, unf_c = abl.generate_trades(ctx, ev_sc, cfg_c, sw, "scanner")
            ftr, unf_f = abl.generate_trades(ctx, ev_sc, cfg_f, sw, "scanner")
            for grid_name, starts in grids.items():
                rows = []
                for sm in starts:
                    r = abl.run_start(ctr, ftr, sm, P, slice_frac, depth,
                                      sw["guard"], 0.0, cfg_c["goal"], cfg_f["goal"])
                    r["sm"] = sm
                    rows.append(r)
                agg = abl.aggregate(rows, len(starts), P, unf_c + unf_f,
                                    len(ctr) + len(ftr),
                                    rule="combined_stack",
                                    variant=f"stack_push_{push:g}")
                agg.update({"tier": tier_key, "path": "scanner", "grid": grid_name,
                            "label": f"combined stack, push {push:g}%"})
                for hname, sel in (("first_half", [r for r in rows if r["sm"] < half]),
                                   ("second_half", [r for r in rows if r["sm"] >= half])):
                    st_n = len([s for s in starts if (s < half) == (hname == "first_half")])
                    hagg = abl.aggregate(sel, st_n, P, 0, len(ctr) + len(ftr))
                    agg[hname] = {k: hagg[k] for k in abl.HALF_KEYS}
                records.append(agg)
        # racer path: winning cooldown 60 min
        sw_r = abl.merge_switches(
            {"overnight": "off", "push_pct": 0.0, "expiry_h": None, "worth": 0.0,
             "exit_wait": 0, "exit_stop_delayed": False, "cooldown_min": 60,
             "guard": {"mode": "off"}}, {})
        ctr, unf_c = abl.generate_trades(ctx, ev_rc, cfg_r, sw_r, "racer")
        ftr, unf_f = abl.generate_trades(ctx, ev_rc, cfg_r, sw_r, "racer")
        for grid_name, starts in grids.items():
            rows = []
            for sm in starts:
                r = abl.run_start(ctr, ftr, sm, P, slice_frac, depth,
                                  sw_r["guard"], 0.0, cfg_r["goal"], cfg_r["goal"])
                r["sm"] = sm
                rows.append(r)
            agg = abl.aggregate(rows, len(starts), P, unf_c + unf_f,
                                len(ctr) + len(ftr), rule="combined_stack",
                                variant="stack_racer_cd60")
            agg.update({"tier": tier_key, "path": "racer", "grid": grid_name,
                        "label": "combined stack racer cooldown 60 min"})
            for hname, sel in (("first_half", [r for r in rows if r["sm"] < half]),
                               ("second_half", [r for r in rows if r["sm"] >= half])):
                st_n = len([s for s in starts if (s < half) == (hname == "first_half")])
                hagg = abl.aggregate(sel, st_n, P, 0, len(ctr) + len(ftr))
                agg[hname] = {k: hagg[k] for k in abl.HALF_KEYS}
            records.append(agg)
        print(f"done {tier_key}", flush=True)
    combos = {}
    for path in ("scanner", "racer"):
        variants = [r["variant"] for r in records
                    if r["path"] == path and r["grid"] == "starts67"
                    and r["tier"] == "t1k"]
        for grid_name in ("starts67", "starts134"):
            for vname in variants:
                parts = [r for r in records if r["path"] == path
                         and r["variant"] == vname and r["grid"] == grid_name
                         and r["tier"] in abl.TIERS]
                if len(parts) != 3:
                    continue
                c = abl.combine_parts(parts, len(grids[grid_name]),
                                      rule="combined_stack", variant=vname)
                c.update({"path": path, "grid": grid_name})
                for hname in ("first_half", "second_half"):
                    c[hname] = abl.combine_half(parts, hname)
                combos[(path, vname, grid_name)] = c
    # rankings within each path/grid across stack variants + all-as-live baseline
    base_doc = json.loads(BASE_JSON.read_text(encoding="utf-8"))
    for path in ("scanner", "racer"):
        for grid_name in ("starts67", "starts134"):
            base = next(c for c in base_doc["combos"]
                        if c["path"] == path and c["grid"] == grid_name
                        and c["variant"] == "baseline_live")
            group = [(k, v) for k, v in combos.items()
                     if k[0] == path and k[2] == grid_name]
            allrows = [dict(base, path=path, grid=grid_name, variant="baseline_live")]
            allrows += [v for _k, v in group]
            for rank, v in enumerate(sorted(allrows,
                                            key=lambda x: abl.fs.sort_key(x)), 1):
                v["rank"] = rank
                v["rank_of"] = len(allrows)
            for hname in ("first_half", "second_half"):
                hr = sorted(allrows, key=lambda x: abl.fs.sort_key(x[hname]))
                for rank, v in enumerate(hr, 1):
                    v[hname]["rank"] = rank
                    v[hname]["rank_of"] = len(hr)
            combos[(path, "baseline_live", grid_name)] = allrows[0]
    out = {
        "paper_only": True, "live_rule_changed": False,
        "stack": stack_base, "pushes_pct": list(pushes),
        "tiers_ranked": list(abl.TIERS),
        "tier_100k_status": "INSUFFICIENT_SAMPLE",
        "combos": [dict(v, path=k[0], variant=k[1], grid=k[2])
                   for k, v in combos.items()],
        "rows": records,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    L = ["# Combined winning stack ablation — 2026-12-27 (PAPER ONLY)", "",
         "Stack: advisory survival guard (10% min size, 0.9% peak drawdown, 4h pause, "
         "0.5x probe after), overnight no-buy 20:00–24:00 Denver ON, unfilled pick "
         "expiry 6h, racer cooldown 60 min, exit-check wait OFF (0), worth floor OFF. "
         "Scanner pushes tested at 0%, 0.05%, 0.10%. Same tape, Policy A, "
         "$1k/$10k/$25k ranked, $100k INSUFFICIENT_SAMPLE, starts67/starts134.",
         "", "All-as-live baseline is shown beside each stack row. H1/H2 are the "
         "rank inside that half (1 = best by `funded_score`) among baseline + stack rows.",
         ""]
    for path in ("scanner", "racer"):
        L.append(f"## {path} path")
        L.append("")
        L.append("| Grid | Variant | Passes | Pass rate | Net after fees | Pc | 2+ | Floor ended | Survival | Max DD | Trades/start | Rank | H1 | H2 |")
        L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for grid_name in ("starts67", "starts134"):
            order = ["baseline_live"] + [f"stack_push_{p:g}" for p in pushes]
            if path == "racer":
                order = ["baseline_live", "stack_racer_cd60"]
            for vname in order:
                c = combos.get((path, vname, grid_name))
                if not c:
                    continue
                L.append(f"| {grid_name} | `{vname}` | {c['contest_passes']}/{c['starts']} | "
                         f"{c['contest_pass_rate_pct']:.1f}% | "
                         f"${c['lifetime_net_paychecks_usd']:,.0f} | {c['paychecks']} | "
                         f"{c['accounts_streak_ge2']} | {c['floor_ended']}/{c['funded_accounts']} | "
                         f"{c['floor_survival_rate']*100:.1f}% | {c['max_drawdown_pct']:.1f}% | "
                         f"{c['trades_per_start']:.1f} | {c['rank']} | "
                         f"{c['first_half']['rank']} (${c['first_half']['lifetime_net_paychecks_usd']:,.0f}) | "
                         f"{c['second_half']['rank']} (${c['second_half']['lifetime_net_paychecks_usd']:,.0f}) |")
        L.append("")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote combined outputs", flush=True)
    for path in ("scanner", "racer"):
        for grid_name in ("starts67", "starts134"):
            for vname in (["baseline_live"] + [f"stack_push_{p:g}" for p in pushes]
                          if path == "scanner" else ["baseline_live", "stack_racer_cd60"]):
                c = combos.get((path, vname, grid_name))
                if c:
                    print(f"{path} {grid_name} {vname}: pass {c['contest_passes']}/{c['starts']} "
                          f"net {c['lifetime_net_paychecks_usd']:.0f} pc {c['paychecks']} "
                          f"2+ {c['accounts_streak_ge2']} floor {c['floor_ended']} "
                          f"sv {c['floor_survival_rate']*100:.1f} dd {c['max_drawdown_pct']:.1f} "
                          f"tr {c['trades_per_start']:.1f} r{c['rank']} "
                          f"H1 {c['first_half']['rank']} H2 {c['second_half']['rank']}",
                          flush=True)


if __name__ == "__main__":
    main()
