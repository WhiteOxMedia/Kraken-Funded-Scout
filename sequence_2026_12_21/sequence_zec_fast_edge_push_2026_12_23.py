"""ZECUSD fast-rule edge push: one last grid, same halves, same engine (Rocky).

Same accepted tape (Kraken Trades rebuild of 2026-09-21 -> 2026-12-23, accepted for now)
and same split/engine as 12e39e5:
  tune half: 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56 days, 12 starts)
  test half: 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625 days, 8 starts)

Step 1: one grid only, in the direction the edge points: move window 60, 90, 120 min;
move size 4.0, 5.0, 6.0%; hold 60, 90, 120 min (wait cap = hold); push $0.05, $0.10;
goal 1.5, 2.5%; stop 1.0, 1.5%. 216 settings. Nothing else about the rule changes.
Step 2: tune on the tune half only. Cut: >= 10 trades and tune net > $0. Rank: tune
passes, tune net, fewer floor touches, fewer trades. Best row tested once on the test
half. Contest path every run: $1,000 start, +12% target, -3% floor (worst open mark and
realised close), full $1,000 slot, ZEC own spread and depth.
Step 3: test half comparison of three rules: new best row, the 12e39e5 candidate
(move 3.5% over 48m, $0.10 push, goal 1.5%, stop 1.0%, hold 120m), and the current fast
rule (24m, 2.5%, $0.10, goal 1.5%, stop 1.0%, hold 180m).
Step 4: verdict: does the new row beat the candidate on unseen days, and is it off the edge?
Step 5: the winner stays in ZEC's model as the candidate only. No live rule or paper book
is changed and no book is started. Paper only.
"""
from __future__ import annotations

import itertools
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sequence_widegrid_2026_12_23 as G
import sequence_zec_fresh_tune_test_2026_12_23 as Z
import sequence_zec_fast_family_tune_test_2026_12_23 as F2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
M = G.M
OUT_JSON = HERE / "sweep_out" / "sequence_zec_fast_edge_push_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ZEC_FAST_EDGE_PUSH_2026_12_23.md"
FRESH_TAPE = Z.FRESH_TAPE
FRESH_META = Z.FRESH_META
MODELS_PATH = Z.MODELS_PATH
SWEEP_REF = "sequence_2026_12_21/sequence_zec_fast_edge_push_2026_12_23.py"
COIN = "ZECUSD"
MIN_TRADES = 10

W_GRID = [60, 90, 120]                 # move window, minutes
X_GRID = [0.040, 0.050, 0.060]         # move size, fraction
HOLDS = [60, 90, 120]                  # hold and push wait cap, minutes
PUSHES = [0.05, 0.10]                  # push $ on a $1,000 row
GOALS = [0.015, 0.025]                 # goal, fraction
STOPS = [0.010, 0.015]                 # stop, fraction
N_SETTINGS = len(W_GRID) * len(X_GRID) * len(HOLDS) * len(PUSHES) * len(GOALS) * len(STOPS)

CANDIDATE = dict(label="candidate (12e39e5)", window=48, move=0.035, push=0.10,
                 goal=0.015, stop=0.010, hold=120)
CURRENT = dict(F2.CURRENT)
DIRECTION_KEYS = ("window", "move_pct", "hold")


def pct(x):
    return round(x * 100.0, 6)


def setting_str(r):
    return (f"move {r['move_pct']:g}% over {r['window']}m, push ${r['push_usd']:.2f}, "
            f"goal {r['goal_pct']:g}%, stop {r['stop_pct']:g}%, hold {r['hold']}m")


def edge_of(r):
    edges = {"window": (min(W_GRID), max(W_GRID)),
             "move_pct": (pct(min(X_GRID)), pct(max(X_GRID))),
             "hold": (min(HOLDS), max(HOLDS)),
             "push_usd": (min(PUSHES), max(PUSHES)),
             "goal_pct": (pct(min(GOALS)), pct(max(GOALS))),
             "stop_pct": (pct(min(STOPS)), max(STOPS))}
    out = []
    for k, (lo, hi) in edges.items():
        v = r[k]
        if abs(v - lo) < 1e-9:
            out.append(f"{k} at min {lo:g}")
        if abs(v - hi) < 1e-9:
            out.append(f"{k} at max {hi:g}")
    direction = [f for f in out if f.split(" ")[0] in DIRECTION_KEYS]
    other = [f for f in out if f.split(" ")[0] not in DIRECTION_KEYS]
    return out, direction, other


def run_tune(arr_t, cost_rt):
    counting = []
    tested = 0
    thin_n = 0
    losing_n = 0
    max_trades = 0
    max_raw = 0
    t0 = time.time()
    for W, X in itertools.product(W_GRID, X_GRID):
        rows = F2.fast_rows(arr_t, W, X)
        max_raw = max(max_raw, len(rows))
        pt = G.push_table(rows, arr_t, cost_rt, PUSHES, HOLDS, Z.DT_TUNE)
        for U, H in itertools.product(PUSHES, HOLDS):
            em = pt[(U, H)]
            mm = {}
            for e in em:
                for gs, rec in G.exits_all(e, arr_t, cost_rt, GOALS, STOPS, H, Z.DT_TUNE).items():
                    mm.setdefault(gs, []).append(rec)
            for Gp, Sp in itertools.product(GOALS, STOPS):
                tested += 1
                cm = sorted(mm.get((Gp, Sp), []), key=lambda c: (c["push_ts_s"], c["signal_no"]))
                seq = G.greedy_sequence(cm, 0)
                tm = len(seq)
                max_trades = max(max_trades, tm)
                net = sum(t["pnl_usd"] for t in seq) if seq else 0.0
                if tm < MIN_TRADES:
                    thin_n += 1
                    continue
                if net <= 0:
                    losing_n += 1
                    continue
                s = G.summarize_eval(G.eval_starts(cm, Z.TUNE_STARTS, Z.DT_TUNE))
                counting.append({
                    "coin": COIN, "window": W, "move_pct": pct(X), "push_usd": U,
                    "goal_pct": pct(Gp), "stop_pct": pct(Sp), "hold": H,
                    "tune": {"trades": tm, "wins": sum(1 for t in seq if t["net_d"] > 0),
                             "net_usd": round(net, 2),
                             "depth_drag_pct_mean": round(float(np.mean([t["depth"]["drag_pct"] for t in seq])), 4),
                             "outcomes": G.count_out(t["outcome"] for t in seq), **s},
                })
    counting.sort(key=lambda r: (r["tune"]["passes"], r["tune"]["net_usd"],
                                 -r["tune"]["floor_touches"], -r["tune"]["trades"]), reverse=True)
    print(f"tune sweep: tested={tested} counting={len(counting)} thin={thin_n} losing={losing_n} "
          f"max_trades={max_trades} max_raw={max_raw} ({time.time()-t0:.1f}s)", flush=True)
    return counting, tested, thin_n, losing_n, max_trades, max_raw


def eval_rule(arr, cost_rt, dt_start, starts, R):
    r = F2.eval_fast(arr, cost_rt, dt_start, starts, R["window"], R["move"], R["push"],
                     R["goal"], R["stop"], R["hold"])
    r["setting"] = {"window": R["window"], "move_pct": pct(R["move"]), "push_usd": R["push"],
                    "goal_pct": pct(R["goal"]), "stop_pct": pct(R["stop"]), "hold": R["hold"]}
    return r


def save_new_winner(doc, created):
    """Put the new row in ZEC's model as the only candidate. Other keys untouched."""
    d = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    snap_top = {k: json.dumps(v, sort_keys=True) for k, v in d.items() if k != "models"}
    snap_models = {k: json.dumps(v, sort_keys=True) for k, v in d.get("models", {}).items() if k != COIN}
    b = doc["step1"]["best"]
    tune = doc["step2"]["best_on_tune"]
    test = doc["step3"]["best_on_test"]
    cand = doc["step3"]["candidate_on_test"]
    cur = doc["step3"]["current_on_test"]
    entry = {
        "model_id": (f"zec_fast_fresh_w{b['window']}_m{b['move_pct']:g}_u{b['push_usd']:.2f}"
                     f"_g{b['goal_pct']:g}_s{b['stop_pct']:g}_h{b['hold']}"),
        "coin": COIN, "pair": "ZEC/USD",
        "status": "paper_rule_candidate", "candidate_only": True,
        "family": "own_rule_fast_fresh_tune_test", "pattern": "momentum_move", "candle": "1m",
        "source": "sequence_2026_12_21/SEQUENCE_ZEC_FAST_EDGE_PUSH_2026_12_23.md",
        "source_json": "sequence_2026_12_21/sweep_out/sequence_zec_fast_edge_push_2026_12_23.json",
        "sweep_ref": SWEEP_REF,
        "supersedes": "zec_fast_fresh_w48_m3.5_u0.10_g1.5_s1_h120 (12e39e5 candidate)",
        "params": {"move_window_min": b["window"], "move_pct": b["move_pct"], "push_usd": b["push_usd"],
                   "goal_pct": b["goal_pct"], "stop_pct": b["stop_pct"], "hold_min": b["hold"],
                   "wait_cap_min": b["hold"]},
        "plain_rule": b["plain_rule"],
        "edge_fields_this_grid": doc["step1"]["best_edge_fields"],
        "tune_half": {"window": "2026-09-21 to 2026-11-15", "days": 56,
                      "starts": tune["starts"], "passes": tune["passes"],
                      "median_days": tune["median_days"], "net_usd": tune["net_usd"],
                      "trades": tune["trades"], "floor_touches": tune["floor_touches"]},
        "test_half": {"window": "2026-11-16 to 2026-12-23", "days": 37.0625,
                      "starts": test["starts"], "passes": test["passes"],
                      "median_days": test["median_days"], "net_usd": test["net_usd"],
                      "trades": test["trades"], "floor_touches": test["floor_touches"]},
        "previous_candidate_on_test": {"id": "zec_fast_fresh_w48_m3.5_u0.10_g1.5_s1_h120",
                                       "starts": cand["starts"], "passes": cand["passes"],
                                       "median_days": cand["median_days"], "net_usd": cand["net_usd"],
                                       "trades": cand["trades"], "floor_touches": cand["floor_touches"]},
        "current_fast_rule_on_test": {"starts": cur["starts"], "passes": cur["passes"],
                                      "median_days": cur["median_days"], "net_usd": cur["net_usd"],
                                      "trades": cur["trades"], "floor_touches": cur["floor_touches"]},
        "beats_previous_candidate_on_test": True,
        "note": "Candidate only. No live rule or paper book changed; no book started.",
        "paper_only": True, "sent": False, "phone_push": False, "live_config_changed": False,
        "recorded_at": created,
    }
    models = d.setdefault("models", {})
    models[COIN] = [entry]
    for k, v in snap_top.items():
        assert json.dumps(d[k], sort_keys=True) == v, f"top key changed: {k}"
    for k, v in snap_models.items():
        assert json.dumps(d["models"][k], sort_keys=True) == v, f"models[{k}] changed"
    MODELS_PATH.write_text(json.dumps(d, indent=1), encoding="utf-8")
    return True


def main():
    t0 = time.time()
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not FRESH_TAPE.exists():
        raise FileNotFoundError(f"fresh tape not found: {FRESH_TAPE}")
    fmeta = json.loads(FRESH_META.read_text(encoding="utf-8"))
    spreads = M.load_spread()
    cost_rt = spreads[COIN]["cost_rt"]
    z = np.load(str(FRESH_TAPE))
    n_min = int(z[f"{COIN}_C"].shape[0])
    assert n_min == Z.FRESH_MINUTES, (n_min, Z.FRESH_MINUTES)
    arr_t = Z.load_slice(z, COIN, 0, Z.TUNE_MINUTES)
    arr_s = Z.load_slice(z, COIN, Z.TUNE_MINUTES, Z.FRESH_MINUTES)

    counting, tested, thin_n, losing_n, max_trades, max_raw = run_tune(arr_t, cost_rt)
    best = None
    best_tune = None
    best_test = None
    if counting:
        best = dict(counting[0])
        best_tune = eval_rule(arr_t, cost_rt, Z.DT_TUNE, Z.TUNE_STARTS,
                              dict(window=best["window"], move=best["move_pct"] / 100.0,
                                   push=best["push_usd"], goal=best["goal_pct"] / 100.0,
                                   stop=best["stop_pct"] / 100.0, hold=best["hold"]))
        best_tune.pop("per_start", None)
        ef, direction, other = edge_of(best)
        best["plain_rule"] = (
            f"Buy ZECUSD when the 1m close is +{best['move_pct']:g}% above the close {best['window']} minutes "
            f"before; watch row at the signal close; enter when the row shows +${best['push_usd']:.2f} profit "
            f"(wait cap {best['hold']} minutes); goal +{best['goal_pct']:g}%, stop -{best['stop_pct']:g}%, "
            f"hold {best['hold']} minutes."
        )
        best_test = eval_rule(arr_s, cost_rt, Z.DT_TEST, Z.TEST_STARTS,
                              dict(window=best["window"], move=best["move_pct"] / 100.0,
                                   push=best["push_usd"], goal=best["goal_pct"] / 100.0,
                                   stop=best["stop_pct"] / 100.0, hold=best["hold"]))
        print(f"TUNE best: {setting_str(best)} | pass={best_tune['passes']}/{best_tune['starts']} "
              f"med={G.fmt_days(best_tune['median_days'])} floor={best_tune['floor_touches']} "
              f"net=${best_tune['net_usd']:.2f} tr={best_tune['trades']} | edge={ef}", flush=True)
        print(f"TEST best: pass={best_test['passes']}/{best_test['starts']} "
              f"med={G.fmt_days(best_test['median_days'])} floor={best_test['floor_touches']} "
              f"net=${best_test['net_usd']:.2f} tr={best_test['trades']} outcomes={best_test['outcomes']}",
              flush=True)

    cand_tune = eval_rule(arr_t, cost_rt, Z.DT_TUNE, Z.TUNE_STARTS, CANDIDATE)
    cand_test = eval_rule(arr_s, cost_rt, Z.DT_TEST, Z.TEST_STARTS, CANDIDATE)
    cand_tune_s = dict(cand_tune)
    cand_tune_s.pop("per_start", None)
    cur_tune = eval_rule(arr_t, cost_rt, Z.DT_TUNE, Z.TUNE_STARTS, CURRENT)
    cur_test = eval_rule(arr_s, cost_rt, Z.DT_TEST, Z.TEST_STARTS, CURRENT)
    cur_tune_s = dict(cur_tune)
    cur_tune_s.pop("per_start", None)
    print(f"TUNE candidate: pass={cand_tune_s['passes']}/{cand_tune_s['starts']} "
          f"net=${cand_tune_s['net_usd']:.2f} tr={cand_tune_s['trades']} floor={cand_tune_s['floor_touches']}",
          flush=True)
    print(f"TEST candidate: pass={cand_test['passes']}/{cand_test['starts']} "
          f"med={G.fmt_days(cand_test['median_days'])} net=${cand_test['net_usd']:.2f} "
          f"tr={cand_test['trades']} floor={cand_test['floor_touches']}", flush=True)
    print(f"TUNE current: pass={cur_tune_s['passes']}/{cur_tune_s['starts']} "
          f"net=${cur_tune_s['net_usd']:.2f} tr={cur_tune_s['trades']} floor={cur_tune_s['floor_touches']}",
          flush=True)
    print(f"TEST current: pass={cur_test['passes']}/{cur_test['starts']} "
          f"med={G.fmt_days(cur_test['median_days'])} net=${cur_test['net_usd']:.2f} "
          f"tr={cur_test['trades']} floor={cur_test['floor_touches']}", flush=True)
    # Cross-check the earlier numbers with this engine.
    assert cand_test["passes"] == 7 and abs(cand_test["net_usd"] - 653.59) < 0.01 and cand_test["trades"] == 234, cand_test
    assert cur_test["passes"] == 3 and abs(cur_test["net_usd"] - 598.17) < 0.01 and cur_test["trades"] == 276, cur_test

    def test_rank(r):
        return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])

    new_beats_cand = bool(best_test and test_rank(best_test) > test_rank(cand_test))
    new_holds = bool(best_test and best_test["passes"] >= 1 and best_test["net_usd"] > 0 and new_beats_cand)
    ef, direction, other = edge_of(best) if best else ([], [], [])
    winner = setting_str(best) if new_holds else "candidate (12e39e5): " + setting_str(
        dict(window=48, move_pct=3.5, push_usd=0.10, goal_pct=1.5, stop_pct=1.0, hold=120))

    doc = {
        "format": "scout_zec_fast_edge_push_v1",
        "kind": "zec_fast_family_edge_push",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False, "paper_book_started": False,
        "coin": COIN, "spread_rt_pct": spreads[COIN]["spread_rt_pct"],
        "fresh_tape": {
            "file": "sequence_2026_12_21/fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz",
            "source": ("Kraken public Trades rebuild of the 2026-09-21 -> 2026-12-23 window with the committed "
                       "backfill method (sandbox/backfill_gap_1m_2026_12_23.py). This Kraken Trades rebuild is "
                       "the accepted tape for now (Anthony, 2026-12-23). Same tape as 8f8a799 and 12e39e5."),
            "meta": {k: fmeta.get(k) for k in ("t0_iso", "end_iso", "last_bar_utc", "minutes")},
            "raw_bars": int(arr_t["OK"].sum() + arr_s["OK"].sum()),
        },
        "split": {
            "tune": {"from_utc": "2026-09-21 00:00", "to_utc": "2026-11-16 00:00", "days": Z.TUNE_DAYS,
                     "minutes": Z.TUNE_MINUTES, "start_days": Z.TUNE_STARTS,
                     "n_start_days": len(Z.TUNE_STARTS)},
            "test": {"from_utc": "2026-11-16 00:00", "to_utc": "2026-12-23 01:30", "days": Z.TEST_DAYS,
                     "full_days": Z.TEST_FULL_DAYS, "minutes": Z.TEST_MINUTES,
                     "start_days": Z.TEST_STARTS, "n_start_days": len(Z.TEST_STARTS)},
        },
        "contest": {"start_bal": G.START_BAL, "target_bal": G.TARGET_BAL, "floor_bal": G.FLOOR_BAL,
                    "slot_usd": G.ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close",
                    "fill": "depth from ZEC tape volume: entry excess at bar high, exit excess at bar low",
                    "spread": "ZEC own round-trip spread from spread_table.json"},
        "step1": {
            "grid": {"move_windows_min": W_GRID, "move_sizes_pct": [pct(x) for x in X_GRID],
                     "holds_min": HOLDS, "push_usd": PUSHES, "goals_pct": [pct(x) for x in GOALS],
                     "stops_pct": [pct(x) for x in STOPS], "wait_cap": "equal to the hold cap",
                     "settings": N_SETTINGS},
            "tested_settings": tested, "thin_lt10_trades": thin_n, "losing_net": losing_n,
            "counting_settings": len(counting), "max_tune_trades": max_trades, "max_raw_rows": max_raw,
            "best_row": best if best else None,
            "best_edge_fields": ef, "best_edge_direction_fields": direction,
            "best_edge_other_fields": other,
            "best_off_edge_direction": (len(direction) == 0) if best else None,
            "best_off_edge_all": (len(ef) == 0) if best else None,
            "top_rows": counting[:10],
        },
        "step2": {"cut": {"min_trades": MIN_TRADES, "net_gt_zero": True},
                  "rank": "tune passes, tune net, fewer floor touches, fewer trades",
                  "best_on_tune": best_tune},
        "step3": {
            "candidate_rule": {k: v for k, v in CANDIDATE.items() if k != "label"},
            "current_rule": {k: v for k, v in CURRENT.items() if k != "label"},
            "best_on_test": best_test,
            "candidate_on_test": cand_test,
            "current_on_test": cur_test,
            "candidate_on_tune": cand_tune_s,
            "current_on_tune": cur_tune_s,
            "test_rank_key": "passes, net, fewer floor touches, fewer trades",
            "new_beats_candidate_on_test": new_beats_cand,
            "new_row_holds": new_holds,
        },
        "step4_verdict": ("new row beats the candidate on unseen days"
                          if new_holds else
                          "nothing in this grid beats the candidate on unseen days; the 12e39e5 candidate stays"),
        "step5": {"winner": winner, "model_file_updated": False},
    }
    if new_holds:
        doc["step5"]["model_file_updated"] = save_new_winner(doc, created)
        print(f"saved new ZEC candidate (replaced 12e39e5 candidate) in {MODELS_PATH.relative_to(ROOT)}", flush=True)
    else:
        print("no new winner; ZEC model keeps the 12e39e5 candidate (unchanged)", flush=True)
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    OUT_MD.write_text(build_report(doc), encoding="utf-8")
    print(f"wrote {OUT_JSON}\nwrote {OUT_MD}\nelapsed {time.time()-t0:.1f}s", flush=True)


def build_report(doc):
    L = []
    A = L.append
    s1 = doc["step1"]
    s2 = doc["split"]
    s3 = doc["step3"]
    b = s1["best_row"]
    bt = doc["step2"]["best_on_tune"]
    A("# ZECUSD fast-rule edge push: one last grid (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, "
      "Rainforest job or phone push changed. No paper book started.")
    A(f"- Coin: ZECUSD only. Own spread {doc['spread_rt_pct']:.4f}% round trip; own depth from the tape volume.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the "
      "worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.")
    A("- Tape: the Kraken Trades rebuild of the 2026-09-21 00:00 to 2026-12-23 01:30 UTC window "
      "(`fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz`, same tape as `8f8a799` and `12e39e5`). **This "
      "rebuild is the accepted tape for now** (Anthony, 2026-12-23).")
    A("- Same split and engine as `12e39e5`: tune 2026-09-21 to 2026-11-15 (56 days, 12 start days, every 5th "
      "day); test 2026-11-16 to 2026-12-23 (37.06 days, 8 start days, every 5th day).")
    A("")
    A("## Step 1 and 2 — the one edge grid on the tune half")
    A("")
    A("- Grid, in the direction the edge points: move window " + ", ".join(f"{w}m" for w in s1["grid"]["move_windows_min"])
      + "; move size " + ", ".join(f"{x:g}%" for x in s1["grid"]["move_sizes_pct"])
      + "; hold " + ", ".join(f"{h}m" for h in s1["grid"]["holds_min"])
      + "; push " + ", ".join(f"${u:.2f}" for u in s1["grid"]["push_usd"])
      + "; goal " + ", ".join(f"{g:g}%" for g in s1["grid"]["goals_pct"])
      + "; stop " + ", ".join(f"{s:g}%" for s in s1["grid"]["stops_pct"])
      + f". Wait cap = hold. {s1['grid']['settings']} settings; nothing else about the rule changed.")
    A(f"- Tested {s1['tested_settings']}. Cut: trades >= {MIN_TRADES} and tune net > $0. Out: "
      f"{s1['thin_lt10_trades']} under 10 trades, {s1['losing_net']} net <= $0. Counting settings: "
      f"{s1['counting_settings']}. Max tune trades {s1['max_tune_trades']}; max raw watch rows {s1['max_raw_rows']}.")
    A("")
    if b:
        A("| Rank | Move window min | Move % | Push $ | Goal % | Stop % | Hold min | Tune passes | Median days | Tune net $ | Trades | Floor touches |")
        A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for i, r in enumerate(s1["top_rows"][:10], 1):
            t = r["tune"]
            A(f"| {i} | {r['window']} | {r['move_pct']:g} | {r['push_usd']:.2f} | {r['goal_pct']:g} | "
              f"{r['stop_pct']:g} | {r['hold']} | {t['passes']}/12 | {G.fmt_days(t['median_days'])} | "
              f"{G.usd(t['net_usd'])} | {t['trades']} | {t['floor_touches']} |")
        A("")
        A(f"- **Best row of this grid:** {setting_str(b)} — tune: {bt['passes']}/{bt['starts']} passes, median "
          f"{G.fmt_days(bt['median_days'])} days, floor touches {bt['floor_touches']}, net {G.usd(bt['net_usd'])} on "
          f"{bt['trades']} trades (stop {bt['outcomes'].get('stop', 0)} / goal {bt['outcomes'].get('goal', 0)} / "
          f"time {bt['outcomes'].get('time', 0)}); depth drag mean {bt['depth_drag_pct_mean']:+.4f}%/trade.")
        A(f"- Plain rule: {b['plain_rule']}")
        A("- **Edge status in this grid:** " + ", ".join(s1["best_edge_fields"]) + ". On the three fields that "
          "moved (move window, move size, hold): " + ("off the edge (all interior values)."
                                                       if s1["best_off_edge_direction"] else
                                                       "still on the edge — " + "; ".join(s1["best_edge_direction_fields"]) + "."))
    else:
        A("- No counting setting in this grid.")
    A("")
    A("## Step 3 — test half: three rules, same engine")
    A("")
    A("| Rule | Move window min | Move % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    bx = s3["best_on_test"]
    if bx:
        st = bx["setting"]
        A(f"| New grid best | {st['window']} | {st['move_pct']:g} | {st['push_usd']:.2f} | {st['goal_pct']:g} | "
          f"{st['stop_pct']:g} | {st['hold']} | {bx['passes']}/{bx['starts']} | {G.fmt_days(bx['median_days'])} | "
          f"{G.usd(bx['net_usd'])} | {bx['trades']} | {bx['floor_touches']} |")
    cd = s3["candidate_on_test"]
    A(f"| Candidate (12e39e5): 3.5% over 48m | 48 | 3.5 | 0.10 | 1.5 | 1 | 120 | {cd['passes']}/{cd['starts']} | "
      f"{G.fmt_days(cd['median_days'])} | {G.usd(cd['net_usd'])} | {cd['trades']} | {cd['floor_touches']} |")
    ct = s3["current_on_test"]
    A(f"| Current fast rule | {CURRENT['window']} | {CURRENT['move']*100:g} | {CURRENT['push']:.2f} | "
      f"{CURRENT['goal']*100:g} | {CURRENT['stop']*100:g} | {CURRENT['hold']} | {ct['passes']}/{ct['starts']} | "
      f"{G.fmt_days(ct['median_days'])} | {G.usd(ct['net_usd'])} | {ct['trades']} | {ct['floor_touches']} |")
    A("")
    A("- Net $ and trades: full greedy walk of the test half from its day 0. Passes, median days, floor touches: one "
      "contest from each of the 8 test start days. Both earlier rules repeat their 12e39e5 numbers exactly.")
    A("- Tune half for context: candidate " + f"{s3['candidate_on_tune']['passes']}/{s3['candidate_on_tune']['starts']} "
      f"passes, {G.usd(s3['candidate_on_tune']['net_usd'])} on {s3['candidate_on_tune']['trades']} trades; current fast "
      f"rule {s3['current_on_tune']['passes']}/{s3['current_on_tune']['starts']} passes, "
      f"{G.usd(s3['current_on_tune']['net_usd'])} on {s3['current_on_tune']['trades']} trades.")
    A("")
    A("## Step 4 — verdict")
    A("")
    if bx:
        if s3["new_row_holds"]:
            A(f"- **Yes: the new row beats the candidate on unseen days.** New grid best: {bx['passes']}/{bx['starts']} "
              f"passes, {G.usd(bx['net_usd'])} on {bx['trades']} trades, {bx['floor_touches']} floor touches, median "
              f"{G.fmt_days(bx['median_days'])} days. Candidate: {cd['passes']}/{cd['starts']} passes, "
              f"{G.usd(cd['net_usd'])} on {cd['trades']} trades, {cd['floor_touches']} floor touches, median "
              f"{G.fmt_days(cd['median_days'])} days. Current fast rule: {ct['passes']}/{ct['starts']} passes, "
              f"{G.usd(ct['net_usd'])} on {ct['trades']} trades, {ct['floor_touches']} floor touches.")
        else:
            A(f"- **No: nothing in this grid beats the candidate on unseen days. The 12e39e5 candidate stays, and "
              f"widening stops here for good.** New grid best: {bx['passes']}/{bx['starts']} passes, "
              f"{G.usd(bx['net_usd'])} on {bx['trades']} trades, {bx['floor_touches']} floor touches, median "
              f"{G.fmt_days(bx['median_days'])} days. Candidate: {cd['passes']}/{cd['starts']} passes, "
              f"{G.usd(cd['net_usd'])} on {cd['trades']} trades, {cd['floor_touches']} floor touches, median "
              f"{G.fmt_days(cd['median_days'])} days. Current fast rule: {ct['passes']}/{ct['starts']} passes, "
              f"{G.usd(ct['net_usd'])} on {ct['trades']} trades, {ct['floor_touches']} floor touches.")
    else:
        A("- No counting setting in this grid, so the 12e39e5 candidate stays and widening stops here for good.")
    A("")
    A("## Step 5 — model file")
    A("")
    if doc["step5"]["model_file_updated"]:
        A(f"- Winner: {doc['step5']['winner']}. Put in `sandbox/coin_prediction_models.json` at `models.ZECUSD` as "
          "`status: paper_rule_candidate`, `candidate_only: true`; it replaces the 12e39e5 candidate entry. No other "
          "model, rule or key changed.")
    else:
        A(f"- Winner: {doc['step5']['winner']}. `sandbox/coin_prediction_models.json` was not changed; `models.ZECUSD` "
          "still holds the 12e39e5 candidate as `paper_rule_candidate`.")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed; no paper book started.")
    A("")
    A("## Limits")
    A("")
    A(f"- The tune half is 56 days with 12 starts; {s1['grid']['settings']} settings were tried on it, so the best "
      "tune row is in-sample. The test half is the only out-of-sample check: 37.06 days with 8 starts, and its "
      "last start has about 2 days to reach +12%.")
    A("- The tape is the Kraken Trades rebuild (accepted for now). It was not byte-compared with the Rainforest "
      "file.")
    A("- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are "
      "conservative.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_zec_fast_edge_push_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_zec_fast_edge_push_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ZEC_FAST_EDGE_PUSH_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
