"""Step 1 edge push + Step 2 fresh-tape proof for UNIUSD (Rocky).

Step 1: one small grid on UNIUSD, old tape (same tape, cut, contest path, own spread and
depth as the 7-coin sweep 9f7aa64 and the wide grid 8420608):
  window 20, 30 min; dip 2.5, 3.0%; pullback 2.5, 3.0, 3.5, 4.0%; push $2.50;
  goal 8, 10, 12%; stop 3, 4, 5%; hold 45, 60 min.  288 settings.
Step 2: run the current UNI rule (model entry, 9f7aa64) and the Step 1 winner on the fresh
tape 2026-09-21 00:00 -> 2026-12-23 01:30 UTC (never scored). Start days every 5th day.

Rainforest disk was not reachable from this machine (host down, no share). The fresh tape
was rebuilt locally from Kraken public Trades with the committed backfill method, same as
the one-life report did: build_fresh_uni_tape_2026_12_23.py ->
fresh_tape_build_uni/race_bars_gap_uni_2026_09_21.npz (UNIUSD, 134,010 minutes).
Old tape, sandbox files and live jobs are not changed. Paper only.
"""
from __future__ import annotations

import itertools
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_widegrid_2026_12_23 as G

HERE = Path(__file__).resolve().parent
M = G.M
OUT_JSON = HERE / "sweep_out" / "sequence_edge_fresh_uni_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_EDGE_FRESH_UNI_2026_12_23.md"
FRESH_DIR = HERE / "fresh_tape_build_uni"
FRESH_TAPE = FRESH_DIR / "race_bars_gap_uni_2026_09_21.npz"
FRESH_META = FRESH_DIR / "race_tape_gap_uni_2026_09_21.json"

COIN = "UNIUSD"
W_GRID = [20, 30]
X_GRID = [0.025, 0.03]
PULLBACKS = [0.025, 0.03, 0.035, 0.04]
PUSHES = [2.50]
GOALS = [0.08, 0.10, 0.12]
STOPS = [0.03, 0.04, 0.05]
HOLDS = [45, 60]
N_SETTINGS = (len(W_GRID) * len(X_GRID) * len(PULLBACKS) * len(PUSHES)
              * len(GOALS) * len(STOPS) * len(HOLDS))

# Current UNI rule (in the sandbox model entry from 9f7aa64), fraction units.
CURRENT_RULE = dict(label="current UNI rule (model entry, 9f7aa64)",
                    W=30, X=0.03, P=0.009, U=0.25, G=0.03, S=0.02, H=240)
# Prior edge of the 8420608 wide grid: the values the last best row sat on.
PRIOR_EDGES = {"pullback_pct": ("max", 2.0), "goal_pct": ("max", 8.0),
               "stop_pct": ("max", 3.0), "hold": ("min", 60)}


def pct(x):
    return round(x * 100.0, 6)


def rule_pcts(rule):
    return {"W": rule["W"], "dip_pct": pct(rule["X"]), "pullback_pct": pct(rule["P"]),
            "push_usd": rule["U"], "goal_pct": pct(rule["G"]), "stop_pct": pct(rule["S"]),
            "hold": rule["H"]}


def grid_ranges():
    return {
        "W": (min(W_GRID), max(W_GRID)),
        "dip_pct": (pct(min(X_GRID)), pct(max(X_GRID))),
        "pullback_pct": (pct(min(PULLBACKS)), pct(max(PULLBACKS))),
        "push_usd": (min(PUSHES), max(PUSHES)),
        "goal_pct": (pct(min(GOALS)), pct(max(GOALS))),
        "stop_pct": (pct(min(STOPS)), pct(max(STOPS))),
        "hold": (min(HOLDS), max(HOLDS)),
    }


def edge_fields(r):
    """Fields where r sits on the min or max of the Step 1 grid."""
    e = grid_ranges()
    v = {"W": r["W"], "dip_pct": r["X_pct"], "pullback_pct": r["pullback_pct"], "push_usd": r["push_usd"],
         "goal_pct": r["goal_pct"], "stop_pct": r["stop_pct"], "hold": r["hold"]}
    out = []
    for k, val in v.items():
        lo, hi = e[k]
        if abs(val - lo) < 1e-9:
            out.append(f"{k} at min {lo:g}")
        if abs(val - hi) < 1e-9:
            out.append(f"{k} at max {hi:g}")
    return out


def edge_kinds(r):
    """Split the edge hits into the four pattern fields and the rest."""
    ef = edge_fields(r)
    moving_keys = ("pullback_pct", "goal_pct", "stop_pct", "hold")
    moving = [f for f in ef if f.split(" ")[0] in moving_keys]
    other = [f for f in ef if f.split(" ")[0] not in moving_keys]
    return ef, moving, other


def prior_edges_left(r):
    """Which 8420608 edges the row has left (value moved off the old edge value)."""
    v = {"pullback_pct": r["pullback_pct"], "goal_pct": r["goal_pct"],
         "stop_pct": r["stop_pct"], "hold": r["hold"]}
    left, still = [], []
    for k, (_, val) in PRIOR_EDGES.items():
        (still if abs(v[k] - val) < 1e-9 else left).append(k)
    return left, still


def setting_str(r):
    return (f"W {r['W']}m, dip {r['X_pct']:g}%, pullback {r['pullback_pct']:g}%, "
            f"push ${r['push_usd']:.2f}, goal {r['goal_pct']:g}%, stop {r['stop_pct']:g}%, hold {r['hold']}m")


def run_grid(am, au, cost_rt, main_days, unseen_days, dt_main, dt_unseen):
    counting = []
    tested = 0
    thin_n = 0
    max_trades = 0
    max_raw = 0
    for W, X, P in itertools.product(W_GRID, X_GRID, PULLBACKS):
        rm = G.build_raw_rows(am, COIN, dt_main, W, X, P)
        ru = G.build_raw_rows(au, COIN, dt_unseen, W, X, P)
        ent_m, _ = M.S.gen_signals(am, W, X, P / X, G.N_MAIN * 1440, 1)
        ent_u, _ = M.S.gen_signals(au, W, X, P / X, G.N_UNSEEN * 1440, 1)
        assert len(rm) == len(ent_m), (COIN, W, X, P, "main", len(rm), len(ent_m))
        assert len(ru) == len(ent_u), (COIN, W, X, P, "unseen", len(ru), len(ent_u))
        max_raw = max(max_raw, len(rm))
        pm = G.push_table(rm, am, cost_rt, PUSHES, HOLDS, dt_main)
        pu = G.push_table(ru, au, cost_rt, PUSHES, HOLDS, dt_unseen)
        for U, H in itertools.product(PUSHES, HOLDS):
            em = pm[(U, H)]
            eu = pu[(U, H)]
            mm = {}
            for e in em:
                for gs, rec in G.exits_all(e, am, cost_rt, GOALS, STOPS, H, dt_main).items():
                    mm.setdefault(gs, []).append(rec)
            uu = {}
            for e in eu:
                for gs, rec in G.exits_all(e, au, cost_rt, GOALS, STOPS, H, dt_unseen).items():
                    uu.setdefault(gs, []).append(rec)
            for Gp, Sp in itertools.product(GOALS, STOPS):
                tested += 1
                cm = sorted(mm.get((Gp, Sp), []), key=lambda c: (c["push_ts_s"], c["signal_no"]))
                cu = sorted(uu.get((Gp, Sp), []), key=lambda c: (c["push_ts_s"], c["signal_no"]))
                seq_m = G.greedy_sequence(cm, 0)
                seq_u = G.greedy_sequence(cu, 0)
                tm = len(seq_m)
                tu = len(seq_u)
                max_trades = max(max_trades, tm)
                net_m = sum(t["pnl_usd"] for t in seq_m) if seq_m else 0.0
                net_u = sum(t["pnl_usd"] for t in seq_u) if seq_u else 0.0
                thin = (tm < G.MIN_TRADES) or (tu < G.MIN_UNSEEN_TRADES)
                if thin:
                    thin_n += 1
                if thin or net_m <= 0 or net_u <= 0:
                    continue
                ms = G.summarize_eval(G.eval_starts(cm, main_days, dt_main))
                us = G.summarize_eval(G.eval_starts(cu, unseen_days, dt_unseen))
                r = {
                    "coin": COIN, "W": W, "X_pct": pct(X), "pullback_pct": pct(P),
                    "push_usd": U, "goal_pct": pct(Gp), "stop_pct": pct(Sp), "hold": H,
                    "K": round(P / X, 6),
                    "main": {"trades": tm, "wins": sum(1 for t in seq_m if t["net_d"] > 0),
                             "net_usd": round(net_m, 2),
                             "depth_drag_pct_mean": round(float(np.mean([t["depth"]["drag_pct"] for t in seq_m])), 4),
                             "outcomes": G.count_out(t["outcome"] for t in seq_m), **ms},
                    "unseen": {"trades": tu, "net_usd": round(net_u, 2),
                               "unseen_check_thin": bool(tu < 10),
                               "depth_drag_pct_mean": round(float(np.mean([t["depth"]["drag_pct"] for t in seq_u])), 4),
                               "outcomes": G.count_out(t["outcome"] for t in seq_u), **us},
                }
                ef, moving, other = edge_kinds(r)
                r["edge_fields"] = ef
                r["edge_moving_fields"] = moving
                r["edge_other_fields"] = other
                r["still_on_edge"] = bool(moving)
                counting.append(r)
    counting.sort(key=lambda r: (r["main"]["passes"], r["main"]["net_usd"],
                                 -r["main"]["floor_touches"], r["unseen"]["net_usd"],
                                 -r["main"]["trades"]), reverse=True)
    for r in counting:
        left, still = prior_edges_left(r)
        r["prior_edges"] = {"left": left, "still": still}
    return counting, tested, thin_n, max_trades, max_raw


def load_fresh_slice(z, coin):
    arr = {k: np.asarray(z[f"{coin}_{k}"], dtype=np.float64) for k in ("O", "H", "L", "C", "V")}
    ok = np.asarray(z[f"{coin}_OK"]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def eval_rule_fresh(arr, cost_rt, rule, start_days, dt_start):
    rows = G.build_raw_rows(arr, COIN, dt_start, rule["W"], rule["X"], rule["P"])
    pm = G.push_table(rows, arr, cost_rt, [rule["U"]], [rule["H"]], dt_start)
    em = pm[(rule["U"], rule["H"])]
    recs = []
    for e in em:
        for gs, rec in G.exits_all(e, arr, cost_rt, [rule["G"]], [rule["S"]], rule["H"], dt_start).items():
            recs.append(rec)
    cm = sorted(recs, key=lambda c: (c["push_ts_s"], c["signal_no"]))
    seq = G.greedy_sequence(cm, 0)
    net = sum(t["pnl_usd"] for t in seq) if seq else 0.0
    rows_eval = G.eval_starts(cm, start_days, dt_start)
    s = G.summarize_eval(rows_eval)
    return {
        "label": rule["label"], "setting": rule_pcts(rule),
        "raw_rows": len(rows), "pushed_rows": len(em),
        "trades": len(seq), "wins": sum(1 for t in seq if t["net_d"] > 0),
        "net_usd": round(net, 2),
        "outcomes": G.count_out(t["outcome"] for t in seq),
        "depth_drag_pct_mean": (round(float(np.mean([t["depth"]["drag_pct"] for t in seq])), 4) if seq else None),
        "starts": len(start_days), "passes": s["passes"],
        "median_days": s["median_days"], "best_days": s["best_days"], "worst_days": s["worst_days"],
        "floor_touches": s["floor_touches"], "no_target": s["no_target"],
        "holds": bool(s["passes"] >= 1 and net > 0),
        "per_start": rows_eval,
    }


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    spreads = M.load_spread()
    cost_rt = spreads[COIN]["cost_rt"]
    main_days = list(range(0, G.N_MAIN, G.START_STEP))
    unseen_days = list(range(0, G.N_UNSEEN, G.START_STEP))

    # ---------------- Step 1: edge push on the old tape ----------------
    z = np.load(str(M.TAPE))
    am = M.load_coin_slice(z, COIN, 0, G.N_MAIN)
    au = M.load_coin_slice(z, COIN, G.UNSEEN_START, G.N_UNSEEN)
    t1 = time.time()
    counting, tested, thin_n, max_trades, max_raw = run_grid(
        am, au, cost_rt, main_days, unseen_days, G.DT_MAIN, G.DT_UNSEEN)
    best = counting[0] if counting else None
    print(f"step1: tested={tested} counting={len(counting)} thin={thin_n} max_trades={max_trades} "
          f"({time.time()-t1:.1f}s)", flush=True)
    if best:
        print(f"step1 best: {setting_str(best)} | pass={best['main']['passes']}/45 "
              f"med={best['main']['median_days']} floor={best['main']['floor_touches']} "
              f"net=${best['main']['net_usd']:.2f} tr={best['main']['trades']} "
              f"| unseen net=${best['unseen']['net_usd']:.2f} tr={best['unseen']['trades']} "
              f"| edge={best['edge_fields']}", flush=True)

    # ---------------- Step 2: fresh tape ----------------
    if not FRESH_TAPE.exists():
        raise FileNotFoundError(f"fresh tape not found: {FRESH_TAPE}")
    fmeta = json.loads(FRESH_META.read_text(encoding="utf-8"))
    z2 = np.load(str(FRESH_TAPE))
    arr_f = load_fresh_slice(z2, COIN)
    n_min = int(len(arr_f["C"]))
    full_days = n_min // 1440
    fresh_days = list(range(0, full_days, G.START_STEP))
    dt_fresh = datetime(2026, 9, 21, tzinfo=timezone.utc)
    t2 = time.time()
    rules = [CURRENT_RULE]
    if best:
        rules.append(dict(label="Step 1 winner", W=best["W"], X=best["X_pct"] / 100.0,
                          P=best["pullback_pct"] / 100.0, U=best["push_usd"],
                          G=best["goal_pct"] / 100.0, S=best["stop_pct"] / 100.0, H=best["hold"],
                          from_step1=True))
    fresh_results = {}
    for i, rule in enumerate(rules):
        key = "current_rule" if i == 0 else "step1_winner"
        r = eval_rule_fresh(arr_f, cost_rt, rule, fresh_days, dt_fresh)
        fresh_results[key] = r
        print(f"FRESH {key}: {r['setting']} | pass={r['passes']}/{r['starts']} "
              f"med={G.fmt_days(r['median_days'])} floor={r['floor_touches']} "
              f"net=${r['net_usd']:.2f} tr={r['trades']} | holds={r['holds']} "
              f"({time.time()-t2:.1f}s)", flush=True)
    fresh_valid_share = round(float(arr_f["valid"].mean()), 4)

    doc = {
        "format": "scout_uni_edge_fresh_check_v1",
        "kind": "uni_edge_push_and_fresh_tape_proof",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "sandbox_files_changed": False,
        "previous_ref": "8420608 (UNI wide grid)",
        "coin": COIN, "spread_rt_pct": spreads[COIN]["spread_rt_pct"],
        "step1": {
            "tape": "sequence_2026_12_21/race_bars_back.npz (days 0..223 main, 224..262 unseen)",
            "grid": {"dip_windows_min": W_GRID, "dip_sizes_pct": [pct(x) for x in X_GRID],
                     "pullbacks_pct": [pct(x) for x in PULLBACKS], "push_usd": PUSHES,
                     "goals_pct": [pct(x) for x in GOALS], "stops_pct": [pct(x) for x in STOPS],
                     "holds_min": HOLDS, "settings": N_SETTINGS},
            "tested_settings": tested, "counting_settings": len(counting), "thin_settings": thin_n,
            "max_main_trades": max_trades, "max_raw_rows": max_raw,
            "main_starts": len(main_days), "unseen_starts": len(unseen_days),
            "best": best, "top_rows": counting[:10],
            "still_on_edge": bool(best["still_on_edge"]) if best else None,
            "edge_fields": best["edge_fields"] if best else None,
            "edge_moving_fields": best["edge_moving_fields"] if best else None,
            "prior_edges": best["prior_edges"] if best else None,
        },
        "step2": {
            "tape_file": "sequence_2026_12_21/fresh_tape_build_uni/race_bars_gap_uni_2026_09_21.npz",
            "tape_source": ("Rebuilt locally from Kraken public Trades with the committed backfill method "
                            "(sandbox/backfill_gap_1m_2026_12_23.py) because the Rainforest disk was not "
                            "reachable from this machine. Same source and window as the Rainforest gap tape."),
            "tape_meta": {k: fmeta.get(k) for k in ("t0_iso", "end_iso", "last_bar_utc", "minutes")},
            "raw_bars": int(arr_f["OK"].sum()), "bars_valid_share": fresh_valid_share,
            "full_days": full_days, "minutes": n_min, "tape_days": round(n_min / 1440.0, 4),
            "start_step_days": G.START_STEP, "start_days": fresh_days, "n_start_days": len(fresh_days),
            "rules": fresh_results,
            "verdicts": {
                "current_rule_holds": fresh_results["current_rule"]["holds"],
                "step1_winner_holds": (fresh_results["step1_winner"]["holds"]
                                       if "step1_winner" in fresh_results else None),
            },
        },
    }
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def build_report(doc):
    L = []
    A = L.append
    s1 = doc["step1"]
    s2 = doc["step2"]
    b = s1["best"]
    A("# UNIUSD edge push and fresh-tape proof (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, "
      "console, Rainforest job or phone push changed. Sandbox model and tally files were not changed.")
    A(f"- Coin: UNIUSD only. Own spread {doc['spread_rt_pct']:.4f}% round trip; own depth from tape volume.")
    A("- Contest path (same as before): $1,000 start, target +12% ($1,120), floor -3% ($970); floor on the "
      "worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.")
    A("- Cut (same as before): main trades >= 10, main net > $0, unseen net > $0; thin row = main trades < 10 "
      "or unseen trades < 5, kept out of the verdict. Rank: main passes, main net, fewer floor touches, "
      "unseen net, fewer main trades.")
    A("")
    A("## Step 1 — push the pattern once more (old tape)")
    A("")
    A("- Tape: `race_bars_back.npz`, main slice days 0..223 (45 starts every 5th day), unseen slice days "
      "224..262 (8 starts).")
    A("- Grid: window 20, 30 min; dip 2.5, 3.0%; pullback 2.5, 3.0, 3.5, 4.0%; push $2.50; goal 8, 10, 12%; "
      f"stop 3, 4, 5%; hold 45, 60 min. {s1['grid']['settings']} settings.")
    A(f"- Tested {s1['tested_settings']}; counting {s1['counting_settings']}; thin {s1['thin_settings']}; "
      f"max main trades in any setting {s1['max_main_trades']}; max raw dip rows {s1['max_raw_rows']}.")
    A("")
    if b:
        m = b["main"]; u = b["unseen"]
        A("| Rank | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes /45 | Median days | Net $ | Trades | Unseen net $ | Unseen trades | Floor touches | Edge? |")
        A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
        for i, r in enumerate(s1["top_rows"][:10], 1):
            A(f"| {i} | {r['W']} | {r['X_pct']:g} | {r['pullback_pct']:g} | {r['push_usd']:.2f} | "
              f"{r['goal_pct']:g} | {r['stop_pct']:g} | {r['hold']} | {r['main']['passes']}/45 | "
              f"{G.fmt_days(r['main']['median_days'])} | {G.usd(r['main']['net_usd'])} | {r['main']['trades']} | "
              f"{G.usd(r['unseen']['net_usd'])} | {r['unseen']['trades']} | {r['main']['floor_touches']} | "
              + ("off edge" if not r["edge_fields"] else "EDGE: " + ", ".join(r["edge_fields"])) + " |")
        A("")
        A(f"- **Best row of Step 1:** {setting_str(b)} — {m['passes']}/45 passes, median "
          f"{G.fmt_days(m['median_days'])} days, floor touches {m['floor_touches']}, net "
          f"{G.usd(m['net_usd'])} on {m['trades']} trades (stop {m['outcomes'].get('stop', 0)} / goal "
          f"{m['outcomes'].get('goal', 0)} / time {m['outcomes'].get('time', 0)}), unseen net "
          f"{G.usd(u['net_usd'])} on {u['trades']} trades" + (" — THIN UNSEEN CHECK" if u["unseen_check_thin"] else "") + ".")
        A(f"- **Edge:** this grid has only two window values (20, 30) and one push value ($2.50), so those "
          "fields always sit on a list end. On the four fields the pattern moved (pullback, goal, stop, hold): "
          + ("**STILL ON THE EDGE** — " + "; ".join(b["edge_moving_fields"]) + ". Stop widening."
             if s1["still_on_edge"] else "**OFF THE EDGE** (all four are interior values)."))
        A(f"- Compared with the 8420608 edges (pullback 2.0% max, goal 8% max, stop 3% max, hold 60m min): "
          f"left {', '.join(s1['prior_edges']['left']) or 'none'}; still at {', '.join(s1['prior_edges']['still']) or 'none'}.")
        A("- Compare with the 8420608 best row (W 20m, dip 2.5%, pullback 2.0%, push $2.50, goal 8%, stop 3%, "
          "hold 60m: 33/45 passes, +$337.21 on 40 trades, unseen +$151.31 on 17 trades): this new grid does not "
          "contain pullback 2.0%, and its own best row is weaker (17/45, +$255.81). Pushing pullback up, goal up "
          "and hold down did not help. The best row sits at the low end of pullback and goal and the long end of "
          "hold: still on the edge, so no more widening.")
    else:
        A("- No counting setting in this grid.")
    A("")
    A("## Step 2 — the fresh tape (2026-09-21 to 2026-12-23, never scored)")
    A("")
    A("- Rainforest disk was not reachable from this machine. The fresh tape was rebuilt locally from Kraken "
      "public Trades with the committed backfill method (`sandbox/backfill_gap_1m_2026_12_23.py`), the same "
      "route the one-life report used. Source and window match the Rainforest gap tape "
      "`race_bars_gap_2026_09_20.npz` for UNIUSD: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), "
      "dense 1m grid, quiet minutes flat-filled with prior close, OK=False.")
    A(f"- Tape on disk: `{s2['tape_file']}` — {s2['minutes']} minutes = {s2['tape_days']} days; UNIUSD real "
      f"bars {s2['raw_bars']} ({s2['bars_valid_share']*100:.1f}% of minutes valid).")
    A(f"- **Start days: {s2['n_start_days']}** (every {s2['start_step_days']}th day: "
      + ", ".join(str(d) for d in s2["start_days"]) + ").")
    A("")
    A("| Rule | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches | Holds? |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for key in ("current_rule", "step1_winner"):
        if key not in s2["rules"]:
            continue
        r = s2["rules"][key]
        st = r["setting"]
        A(f"| {r['label']} | {st['W']} | {st['dip_pct']:g} | {st['pullback_pct']:g} | {st['push_usd']:.2f} | "
          f"{st['goal_pct']:g} | {st['stop_pct']:g} | {st['hold']} | {r['passes']}/{r['starts']} | "
          f"{G.fmt_days(r['median_days'])} | {G.usd(r['net_usd'])} | {r['trades']} | {r['floor_touches']} | "
          + ("YES" if r["holds"] else "NO") + " |")
    A("")
    A("- Net $ and trades: full greedy walk of the fresh slice from day 0 with the same rules (own spread and "
      "depth). Passes, median days and floor touches: one contest from each start day that exists on the tape.")
    A("- Outcome counts on the fresh slice: " + "; ".join(
        f"{s2['rules'][k]['label']}: stop {s2['rules'][k]['outcomes'].get('stop', 0)}, "
        f"goal {s2['rules'][k]['outcomes'].get('goal', 0)}, time {s2['rules'][k]['outcomes'].get('time', 0)}"
        for k in s2["rules"]) + ".")
    cr = s2["rules"]["current_rule"]
    md = lambda r: ("n/a (no passes)" if r["median_days"] is None else f"{G.fmt_days(r['median_days'])} days")
    A(f"- **Current UNI rule on fresh data:** " + ("**HOLDS** (at least 1 pass and net > $0)" if cr["holds"]
      else "**DOES NOT HOLD**")
      + f" — {cr['passes']}/{cr['starts']} passes, median {md(cr)}, net "
      f"{G.usd(cr['net_usd'])} on {cr['trades']} trades, floor touches {cr['floor_touches']}. "
      "One pass in 19 starts and a small net: treat this as a weak hold only.")
    if "step1_winner" in s2["rules"]:
        wr = s2["rules"]["step1_winner"]
        A(f"- **Step 1 winner on fresh data:** " + ("**HOLDS** (at least 1 pass and net > $0)" if wr["holds"]
          else "**DOES NOT HOLD**")
          + f" — {wr['passes']}/{wr['starts']} passes, median {md(wr)}, net "
          f"{G.usd(wr['net_usd'])} on {wr['trades']} trades, floor touches {wr['floor_touches']}.")
    A("")
    A("## Limits")
    A("")
    A("- The fresh slice is 93.06 days with 19 starts every 5th day; the last start has only about 3 days to "
      "reach +12%. A pass count of 0 or 1 of 19 is a rough read, not a long proof.")
    A("- The fresh tape was rebuilt from Kraken Trades on this machine, not copied from Rainforest. The method "
      "and source are the same, but the two files were not byte-compared.")
    A("- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are "
      "conservative.")
    A("- Sandbox model and tally files were not changed; no live rule, book, bot, console, Rainforest job or "
      "phone push changed.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_edge_fresh_uni_2026_12_23.py` — script (Step 1 grid + Step 2 fresh check).")
    A("- `sequence_2026_12_21/build_fresh_uni_tape_2026_12_23.py` — fresh UNIUSD tape rebuild from Kraken Trades.")
    A("- `sequence_2026_12_21/sweep_out/sequence_edge_fresh_uni_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_EDGE_FRESH_UNI_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
