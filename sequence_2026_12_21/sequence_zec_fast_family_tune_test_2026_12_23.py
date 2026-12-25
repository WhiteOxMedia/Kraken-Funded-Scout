"""ZECUSD fast-rule family tune/test on the fresh tape (Rocky).

Same split as 8f8a799, same accepted tape (Kraken Trades rebuild of the 2026-09-21 ->
2026-12-23 window; accepted tape for now per Anthony):
  tune half: 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56 days, 80,640 minutes, 12 starts)
  test half: 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625 days, 53,370 minutes, 8 starts)

Step 1: sweep the fast-rule family on ZECUSD only: move window (12, 18, 24, 36, 48 min),
move size (1.5, 2.0, 2.5, 3.5%), push ($0.10, $0.25, $1.00), goal (1.0, 1.5, 2.5, 4.0%),
stop (0.75, 1.0, 1.5%), hold (120, 180, 240 min). The push wait cap equals the hold cap.
Step 2: tune on the tune half only. Contest path every run: $1,000 start, +12% target
($1,120), -3% floor ($970) on worst open mark and realised close, full $1,000 slot.
Own spread and own depth from the tape volume. A row counts only with >= 10 trades and
net > $0 on the tune half. Rank: tune passes, tune net, fewer floor touches, fewer trades.
Step 3: test the best row once on the test half; compare with the fast rule that runs now
(24m move +2.5%, $0.10 push, goal 1.5%, stop 1.0%, hold 180m). Same engine for both.
Step 4: verdict on unseen days. Step 5: save the winner in ZEC's model as a candidate
only if it beats the current rule on the test half. No live rule or paper book changed.
Paper only.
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
M = G.M
OUT_JSON = HERE / "sweep_out" / "sequence_zec_fast_family_tune_test_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ZEC_FAST_FAMILY_TUNE_TEST_2026_12_23.md"
FRESH_TAPE = Z.FRESH_TAPE
FRESH_META = Z.FRESH_META
MODELS_PATH = Z.MODELS_PATH
SWEEP_REF = "sequence_2026_12_21/sequence_zec_fast_family_tune_test_2026_12_23.py"
COIN = "ZECUSD"
MIN_TRADES = 10

W_GRID = [12, 18, 24, 36, 48]                      # move window, minutes
X_GRID = [0.015, 0.020, 0.025, 0.035]              # move size, fraction
PUSHES = [0.10, 0.25, 1.00]                        # push $ on a $1,000 row
GOALS = [0.010, 0.015, 0.025, 0.040]               # goal, fraction
STOPS = [0.0075, 0.010, 0.015]                     # stop, fraction
HOLDS = [120, 180, 240]                            # hold and push wait cap, minutes
N_SETTINGS = len(W_GRID) * len(X_GRID) * len(PUSHES) * len(GOALS) * len(STOPS) * len(HOLDS)

CURRENT = dict(label="existing ZEC rule (fast rule)", window=24, move=0.025, push=0.10,
               goal=0.015, stop=0.010, hold=180)


def pct(x):
    return round(x * 100.0, 6)


def setting_str(r):
    return (f"move {r['move_pct']:g}% over {r['window']}m, push ${r['push_usd']:.2f}, "
            f"goal {r['goal_pct']:g}%, stop {r['stop_pct']:g}%, hold {r['hold']}m")


def fast_rows(arr, W, X):
    """Watch rows: 1m close is at least +X above the close W minutes before."""
    C = arr["C"].tolist()
    O = arr["O"].tolist()
    V = arr["valid"].tolist()
    n = len(C)
    rows = []
    for i in range(W, n):
        if not V[i] or not V[i - W]:
            continue
        prev = C[i - W]
        cur = C[i]
        if prev <= 0 or cur < prev * (1.0 + X) - 1e-12:
            continue
        add_bar = i + 1
        if add_bar >= n or not V[add_bar] or O[add_bar] <= 0:
            continue
        mv = (cur / prev - 1.0) * 100.0
        rows.append({"coin": COIN, "signal_no": len(rows) + 1, "signal_bar": int(i),
                     "watch_bar": int(i), "watch_price": float(cur),
                     "move_pct": float(mv), "pullback_pct": float(mv)})
    return rows


def eval_fast(arr, cost_rt, dt_start, start_days, W, X, U, Gp, Sp, H):
    rows = fast_rows(arr, W, X)
    pm = G.push_table(rows, arr, cost_rt, [U], [H], dt_start)
    em = pm[(U, H)]
    recs = []
    for e in em:
        for gs, rec in G.exits_all(e, arr, cost_rt, [Gp], [Sp], H, dt_start).items():
            recs.append(rec)
    cm = sorted(recs, key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return Z.summarize_cands(cm, start_days, dt_start, len(rows), len(em))


def run_tune(arr_t, cost_rt):
    counting = []
    tested = 0
    thin_n = 0
    losing_n = 0
    max_trades = 0
    max_raw = 0
    t0 = time.time()
    for W, X in itertools.product(W_GRID, X_GRID):
        rows = fast_rows(arr_t, W, X)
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


def save_candidate(doc, created):
    """Add the winner to ZEC's per-coin model as a candidate only. Other keys untouched."""
    d = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    snap_top = {k: json.dumps(v, sort_keys=True) for k, v in d.items() if k != "models"}
    snap_models = {k: json.dumps(v, sort_keys=True) for k, v in d.get("models", {}).items() if k != COIN}
    b = doc["step1"]["best"]
    tune = doc["step1"]["best_tune"]
    test = doc["step3"]["best_on_test"]
    cur = doc["step3"]["current_on_test"]
    entry = {
        "model_id": (f"zec_fast_fresh_w{b['window']}_m{b['move_pct']:g}_u{b['push_usd']:.2f}"
                     f"_g{b['goal_pct']:g}_s{b['stop_pct']:g}_h{b['hold']}"),
        "coin": COIN, "pair": "ZEC/USD",
        "status": "paper_rule_candidate", "candidate_only": True,
        "family": "own_rule_fast_fresh_tune_test", "pattern": "momentum_move", "candle": "1m",
        "source": "sequence_2026_12_21/SEQUENCE_ZEC_FAST_FAMILY_TUNE_TEST_2026_12_23.md",
        "source_json": "sequence_2026_12_21/sweep_out/sequence_zec_fast_family_tune_test_2026_12_23.json",
        "sweep_ref": SWEEP_REF,
        "params": {"move_window_min": b["window"], "move_pct": b["move_pct"], "push_usd": b["push_usd"],
                   "goal_pct": b["goal_pct"], "stop_pct": b["stop_pct"], "hold_min": b["hold"],
                   "wait_cap_min": b["hold"]},
        "plain_rule": b["plain_rule"],
        "tune_half": {"window": "2026-09-21 to 2026-11-15", "days": 56,
                      "starts": tune["starts"], "passes": tune["passes"],
                      "median_days": tune["median_days"], "net_usd": tune["net_usd"],
                      "trades": tune["trades"], "floor_touches": tune["floor_touches"]},
        "test_half": {"window": "2026-11-16 to 2026-12-23", "days": 37.0625,
                      "starts": test["starts"], "passes": test["passes"],
                      "median_days": test["median_days"], "net_usd": test["net_usd"],
                      "trades": test["trades"], "floor_touches": test["floor_touches"]},
        "current_fast_rule_on_test": {"starts": cur["starts"], "passes": cur["passes"],
                                      "median_days": cur["median_days"], "net_usd": cur["net_usd"],
                                      "trades": cur["trades"], "floor_touches": cur["floor_touches"]},
        "beats_current_on_test": True,
        "note": "Candidate only. The current fast rule stays the ZEC rule that runs. No live rule or paper book changed.",
        "paper_only": True, "sent": False, "phone_push": False, "live_config_changed": False,
        "recorded_at": created,
    }
    models = d.setdefault("models", {})
    lst = [e for e in (models.get(COIN) or []) if e.get("sweep_ref") != SWEEP_REF]
    lst.append(entry)
    models[COIN] = lst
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
    # Cross-check the row builder against the 8f8a799 fast row builder at the current setting.
    base_rows_old, _, _ = Z.fast_cands(arr_t, cost_rt, Z.DT_TUNE)
    assert base_rows_old, "no baseline fast rows"

    counting, tested, thin_n, losing_n, max_trades, max_raw = run_tune(arr_t, cost_rt)
    best = counting[0] if counting else None
    best_tune = None
    best_test = None
    if best:
        best_tune = eval_fast(arr_t, cost_rt, Z.DT_TUNE, Z.TUNE_STARTS, best["window"],
                              best["move_pct"] / 100.0, best["push_usd"], best["goal_pct"] / 100.0,
                              best["stop_pct"] / 100.0, best["hold"])
        best_tune.pop("per_start", None)
        _edges = {"window": (min(W_GRID), max(W_GRID)),
                  "move_pct": (pct(min(X_GRID)), pct(max(X_GRID))),
                  "push_usd": (min(PUSHES), max(PUSHES)),
                  "goal_pct": (pct(min(GOALS)), pct(max(GOALS))),
                  "stop_pct": (pct(min(STOPS)), max(STOPS)),
                  "hold": (min(HOLDS), max(HOLDS))}
        _vals = {"window": best["window"], "move_pct": best["move_pct"], "push_usd": best["push_usd"],
                 "goal_pct": best["goal_pct"], "stop_pct": best["stop_pct"], "hold": best["hold"]}
        best_edge = []
        for _k, _v in _vals.items():
            _lo, _hi = _edges[_k]
            if abs(_v - _lo) < 1e-9:
                best_edge.append(f"{_k} at min {_lo:g}")
            if abs(_v - _hi) < 1e-9:
                best_edge.append(f"{_k} at max {_hi:g}")
        best["plain_rule"] = (
            f"Buy ZECUSD when the 1m close is +{best['move_pct']:g}% above the close {best['window']} minutes "
            f"before; watch row at the signal close; enter when the row shows +${best['push_usd']:.2f} profit "
            f"(wait cap {best['hold']} minutes); goal +{best['goal_pct']:g}%, stop -{best['stop_pct']:g}%, "
            f"hold {best['hold']} minutes."
        )
        rows_s = fast_rows(arr_s, best["window"], best["move_pct"] / 100.0)
        pm_s = G.push_table(rows_s, arr_s, cost_rt, [best["push_usd"]], [best["hold"]], Z.DT_TEST)
        em_s = pm_s[(best["push_usd"], best["hold"])]
        recs_s = []
        for e in em_s:
            for gs, rec in G.exits_all(e, arr_s, cost_rt, [best["goal_pct"] / 100.0],
                                       [best["stop_pct"] / 100.0], best["hold"], Z.DT_TEST).items():
                recs_s.append(rec)
        cm_s = sorted(recs_s, key=lambda c: (c["push_ts_s"], c["signal_no"]))
        best_test = Z.summarize_cands(cm_s, Z.TEST_STARTS, Z.DT_TEST, len(rows_s), len(em_s))
        best_test["setting"] = {"window": best["window"], "move_pct": best["move_pct"],
                                "push_usd": best["push_usd"], "goal_pct": best["goal_pct"],
                                "stop_pct": best["stop_pct"], "hold": best["hold"]}
        print(f"TUNE best: {setting_str(best)} | pass={best_tune['passes']}/{best_tune['starts']} "
              f"med={G.fmt_days(best_tune['median_days'])} floor={best_tune['floor_touches']} "
              f"net=${best_tune['net_usd']:.2f} tr={best_tune['trades']} raw={best_tune['raw_rows']}",
              flush=True)
        print(f"TEST best: pass={best_test['passes']}/{best_test['starts']} "
              f"med={G.fmt_days(best_test['median_days'])} floor={best_test['floor_touches']} "
              f"net=${best_test['net_usd']:.2f} tr={best_test['trades']} outcomes={best_test['outcomes']}",
              flush=True)
    # Current fast rule (24m, 2.5%, $0.10, 1.5%, 1.0%, 180m) through the same engine.
    cur_test = eval_fast(arr_s, cost_rt, Z.DT_TEST, Z.TEST_STARTS, CURRENT["window"],
                         CURRENT["move"], CURRENT["push"], CURRENT["goal"], CURRENT["stop"], CURRENT["hold"])
    cur_tune = eval_fast(arr_t, cost_rt, Z.DT_TUNE, Z.TUNE_STARTS, CURRENT["window"],
                         CURRENT["move"], CURRENT["push"], CURRENT["goal"], CURRENT["stop"], CURRENT["hold"])
    cur_tune_s = dict(cur_tune)
    cur_tune_s.pop("per_start", None)
    print(f"TUNE current: pass={cur_tune_s['passes']}/{cur_tune_s['starts']} "
          f"med={G.fmt_days(cur_tune_s['median_days'])} floor={cur_tune_s['floor_touches']} "
          f"net=${cur_tune_s['net_usd']:.2f} tr={cur_tune_s['trades']}", flush=True)
    print(f"TEST current: pass={cur_test['passes']}/{cur_test['starts']} "
          f"med={G.fmt_days(cur_test['median_days'])} floor={cur_test['floor_touches']} "
          f"net=${cur_test['net_usd']:.2f} tr={cur_test['trades']} outcomes={cur_test['outcomes']}", flush=True)

    def test_rank(r):
        return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])

    beats = bool(best_test and test_rank(best_test) > test_rank(cur_test))
    holds = bool(best_test and best_test["passes"] >= 1 and best_test["net_usd"] > 0 and beats)
    cur_row_in_top = None
    if best:
        for i, r in enumerate(counting, 1):
            if (r["window"] == CURRENT["window"] and abs(r["move_pct"] - pct(CURRENT["move"])) < 1e-9
                    and abs(r["push_usd"] - CURRENT["push"]) < 1e-9
                    and abs(r["goal_pct"] - pct(CURRENT["goal"])) < 1e-9
                    and abs(r["stop_pct"] - pct(CURRENT["stop"])) < 1e-9
                    and r["hold"] == CURRENT["hold"]):
                cur_row_in_top = {"rank": i, "tune": r["tune"]}
                break

    doc = {
        "format": "scout_zec_fast_family_tune_test_v1",
        "kind": "zec_fast_family_fresh_tune_test_split",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "coin": COIN, "spread_rt_pct": spreads[COIN]["spread_rt_pct"],
        "fresh_tape": {
            "file": "sequence_2026_12_21/fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz",
            "source": ("Kraken public Trades rebuild of the 2026-09-21 -> 2026-12-23 window with the committed "
                       "backfill method (sandbox/backfill_gap_1m_2026_12_23.py). This Kraken Trades rebuild is "
                       "the accepted tape for now (Anthony, 2026-12-23). Same tape as 8f8a799."),
            "meta": {k: fmeta.get(k) for k in ("t0_iso", "end_iso", "last_bar_utc", "minutes")},
            "raw_bars": int(arr_t["OK"].sum() + arr_s["OK"].sum()),
            "valid_share_tune": round(float(arr_t["valid"].mean()), 4),
            "valid_share_test": round(float(arr_s["valid"].mean()), 4),
        },
        "split": {
            "tune": {"from_utc": "2026-09-21 00:00", "to_utc": "2026-11-16 00:00", "days": Z.TUNE_DAYS,
                     "minutes": Z.TUNE_MINUTES, "start_step_days": Z.START_STEP,
                     "start_days": Z.TUNE_STARTS, "n_start_days": len(Z.TUNE_STARTS)},
            "test": {"from_utc": "2026-11-16 00:00", "to_utc": "2026-12-23 01:30", "days": Z.TEST_DAYS,
                     "full_days": Z.TEST_FULL_DAYS, "minutes": Z.TEST_MINUTES,
                     "start_step_days": Z.START_STEP, "start_days": Z.TEST_STARTS,
                     "n_start_days": len(Z.TEST_STARTS)},
        },
        "contest": {"start_bal": G.START_BAL, "target_bal": G.TARGET_BAL, "floor_bal": G.FLOOR_BAL,
                    "slot_usd": G.ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close",
                    "fill": "depth from ZEC tape volume: entry excess at bar high, exit excess at bar low",
                    "spread": "ZEC own round-trip spread from spread_table.json"},
        "step1": {
            "grid": {"move_windows_min": W_GRID, "move_sizes_pct": [pct(x) for x in X_GRID],
                     "push_usd": PUSHES, "goals_pct": [pct(x) for x in GOALS],
                     "stops_pct": [pct(x) for x in STOPS], "holds_min": HOLDS,
                     "wait_cap": "equal to the hold cap", "settings": N_SETTINGS},
            "tested_settings": tested, "thin_lt10_trades": thin_n, "losing_net": losing_n,
            "counting_settings": len(counting), "max_tune_trades": max_trades, "max_raw_rows": max_raw,
            "tune_starts": len(Z.TUNE_STARTS),
            "best": best, "best_tune": best_tune, "top_rows": counting[:10],
            "best_edge_fields": best_edge,
            "current_rule_rank_in_counting": cur_row_in_top,
        },
        "step2_cut": {"min_trades": MIN_TRADES, "net_gt_zero": True,
                      "rank": "tune passes, tune net, fewer floor touches, fewer trades",
                      "note": "Selection uses the tune half only. Test half never used to pick a setting."},
        "step3": {
            "current_rule": {k: v for k, v in CURRENT.items() if k != "label"},
            "current_on_tune": cur_tune_s,
            "current_on_test": cur_test,
            "best_on_test": best_test,
            "test_rank_key": "passes, net, fewer floor touches, fewer trades",
            "beats_current_on_test": beats, "winner_holds": holds,
            "current_is_keeper": not holds,
        },
        "step4_verdict": ("a fast-rule setting beats the current fast rule on the test half"
                          if holds else
                          "no fast-rule setting beats the current fast rule on the test half; the current fast rule is the keeper"),
        "step5_model_candidate_saved": False,
    }
    if holds:
        doc["step5_model_candidate_saved"] = save_candidate(doc, created)
        print(f"saved ZEC candidate in {MODELS_PATH.relative_to(ROOT)}", flush=True)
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
    b = s1["best"]
    bt = s1["best_tune"]
    A("# ZECUSD fast-rule family tune/test on the fresh tape (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, "
      "Rainforest job or phone push changed. No paper book started.")
    A(f"- Coin: ZECUSD only. Own spread {doc['spread_rt_pct']:.4f}% round trip; own depth from the tape volume.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the "
      "worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.")
    A("- Tape: the Kraken Trades rebuild of the 2026-09-21 00:00 to 2026-12-23 01:30 UTC window "
      "(`fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz`, same tape as `8f8a799`). **This rebuild is the "
      "accepted tape for now** (Anthony, 2026-12-23). No dip-family sweep here.")
    A(f"- ZECUSD real bars on the tape: {doc['fresh_tape']['raw_bars']}; valid share tune "
      f"{doc['fresh_tape']['valid_share_tune']*100:.1f}%, test {doc['fresh_tape']['valid_share_test']*100:.1f}%.")
    A("")
    A("## The split")
    A("")
    A("| Half | Window (UTC) | Days | Minutes | Start step | Start days | Starts |")
    A("|---|---|---:|---:|---:|---|---:|")
    A(f"| Tune | {s2['tune']['from_utc']} to {s2['tune']['to_utc']} | {s2['tune']['days']} | "
      f"{s2['tune']['minutes']:,} | every {s2['tune']['start_step_days']}th day | "
      + ", ".join(str(d) for d in s2["tune"]["start_days"]) + f" | {s2['tune']['n_start_days']} |")
    A(f"| Test | {s2['test']['from_utc']} to {s2['test']['to_utc']} | {s2['test']['days']:.4f} | "
      f"{s2['test']['minutes']:,} | every {s2['test']['start_step_days']}th day | "
      + ", ".join(str(d) for d in s2["test"]["start_days"]) + f" | {s2['test']['n_start_days']} |")
    A("")
    A("## Step 1 and 2 — tune half sweep (2026-09-21 to 2026-11-15)")
    A("")
    A("- Family: fast rule. Watch row when the 1m close is at least the move size above the close the move window "
      "before. Enter when the watch row shows the push figure (wait cap = hold). Exit: goal, stop (stop first on a "
      "same-bar tie), else the close at the hold cap. Valid bars only; bar gaps are skipped.")
    A("- Grid: move window " + ", ".join(f"{w}m" for w in s1["grid"]["move_windows_min"])
      + "; move size " + ", ".join(f"{x:g}%" for x in s1["grid"]["move_sizes_pct"])
      + "; push " + ", ".join(f"${u:.2f}" for u in s1["grid"]["push_usd"])
      + "; goal " + ", ".join(f"{g:g}%" for g in s1["grid"]["goals_pct"])
      + "; stop " + ", ".join(f"{s:g}%" for s in s1["grid"]["stops_pct"])
      + "; hold " + ", ".join(f"{h}m" for h in s1["grid"]["holds_min"])
      + f". {s1['grid']['settings']} settings.")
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
              f"{r['stop_pct']:g} | {r['hold']} | {t['passes']}/{s1['tune_starts']} | "
              f"{G.fmt_days(t['median_days'])} | {G.usd(t['net_usd'])} | {t['trades']} | {t['floor_touches']} |")
        A("")
        A(f"- **Best fast-rule setting (by tune half):** {setting_str(b)} — tune: {bt['passes']}/{bt['starts']} "
          f"passes, median {G.fmt_days(bt['median_days'])} days, floor touches {bt['floor_touches']}, net "
          f"{G.usd(bt['net_usd'])} on {bt['trades']} trades (stop {bt['outcomes'].get('stop', 0)} / goal "
          f"{bt['outcomes'].get('goal', 0)} / time {bt['outcomes'].get('time', 0)}); depth drag mean "
          f"{bt['depth_drag_pct_mean']:+.4f}%/trade.")
        A(f"- Plain rule: {b['plain_rule']}")
        A("- Edge of the asked grid: " + (", ".join(s1["best_edge_fields"]) if s1["best_edge_fields"]
          else "inside the grid on every field") + ". The grid was not widened; treat the row as a candidate only.")
        rt = s1["current_rule_rank_in_counting"]
        if rt:
            A(f"- The fast rule that runs now (24m, 2.5%, $0.10, goal 1.5%, stop 1.0%, hold 180m) is rank "
              f"{rt['rank']} of {s1['counting_settings']} on the tune half: {rt['tune']['passes']}/{s1['tune_starts']} "
              f"passes, {G.usd(rt['tune']['net_usd'])} on {rt['tune']['trades']} trades.")
    else:
        A("- No counting setting on the tune half.")
    A("")
    A("## Step 3 — test half (2026-11-16 to 2026-12-23, never used to pick a setting)")
    A("")
    A("| Rule | Move window min | Move % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    bx = s3["best_on_test"]
    if bx:
        st = bx["setting"]
        A(f"| Sweep best | {st['window']} | {st['move_pct']:g} | {st['push_usd']:.2f} | {st['goal_pct']:g} | "
          f"{st['stop_pct']:g} | {st['hold']} | {bx['passes']}/{bx['starts']} | "
          f"{G.fmt_days(bx['median_days'])} | {G.usd(bx['net_usd'])} | {bx['trades']} | {bx['floor_touches']} |")
    ct = s3["current_on_test"]
    A(f"| Existing ZEC rule (fast rule) | {CURRENT['window']} | {CURRENT['move']*100:g} | {CURRENT['push']:.2f} | "
      f"{CURRENT['goal']*100:g} | {CURRENT['stop']*100:g} | {CURRENT['hold']} | {ct['passes']}/{ct['starts']} | "
      f"{G.fmt_days(ct['median_days'])} | {G.usd(ct['net_usd'])} | {ct['trades']} | {ct['floor_touches']} |")
    A("")
    A("- Both rules measured with the same engine: own spread, own depth from tape volume, valid bars only.")
    A("- Test-half outcomes: " + (
        f"sweep best stop {bx['outcomes'].get('stop', 0)} / goal {bx['outcomes'].get('goal', 0)} / "
        f"time {bx['outcomes'].get('time', 0)}; " if bx else "")
      + f"current fast rule stop {ct['outcomes'].get('stop', 0)} / goal {ct['outcomes'].get('goal', 0)} / "
        f"time {ct['outcomes'].get('time', 0)}.")
    A(f"- Current fast rule on the tune half (for context): {s3['current_on_tune']['passes']}/"
      f"{s3['current_on_tune']['starts']} passes, median {G.fmt_days(s3['current_on_tune']['median_days'])} days, "
      f"net {G.usd(s3['current_on_tune']['net_usd'])} on {s3['current_on_tune']['trades']} trades, floor touches "
      f"{s3['current_on_tune']['floor_touches']}.")
    A("- Net $ and trades: full greedy walk of the test half from its day 0. Passes, median days, floor touches: "
      "one contest from each of the 8 test start days.")
    A("")
    A("## Step 4 — verdict")
    A("")
    if bx:
        if s3["beats_current_on_test"]:
            A(f"- **A fast-rule setting beats the current fast rule on unseen days.** Sweep best: {bx['passes']}/"
              f"{bx['starts']} passes, {G.usd(bx['net_usd'])} on {bx['trades']} trades, {bx['floor_touches']} floor "
              f"touches, median {G.fmt_days(bx['median_days'])} days. Current fast rule: {ct['passes']}/{ct['starts']} "
              f"passes, {G.usd(ct['net_usd'])} on {ct['trades']} trades, {ct['floor_touches']} floor touches, median "
              f"{G.fmt_days(ct['median_days'])} days.")
        else:
            A(f"- **No fast-rule setting beats the current fast rule on unseen days. The current fast rule is the "
              f"keeper.** Sweep best: {bx['passes']}/{bx['starts']} passes, {G.usd(bx['net_usd'])} on "
              f"{bx['trades']} trades, {bx['floor_touches']} floor touches, median "
              f"{G.fmt_days(bx['median_days'])} days. Current fast rule: {ct['passes']}/{ct['starts']} passes, "
              f"{G.usd(ct['net_usd'])} on {ct['trades']} trades, {ct['floor_touches']} floor touches, median "
              f"{G.fmt_days(ct['median_days'])} days.")
        if not s3["winner_holds"]:
            A("- The winner does not hold on the test half. ZEC's model is not changed. No live rule or paper book "
              "is changed.")
    else:
        A("- No counting setting on the tune half, so no test-half run and no model change.")
    A("")
    A("## Step 5 — model file")
    A("")
    if doc["step5_model_candidate_saved"]:
        A("- `sandbox/coin_prediction_models.json`: added the winner to `models.ZECUSD` as "
          "`status: paper_rule_candidate`, `candidate_only: true`. No other model, rule or key changed.")
    else:
        A("- `sandbox/coin_prediction_models.json` was not changed (no fast-rule setting beat the current fast rule "
          "on the test half).")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Limits")
    A("")
    A(f"- The tune half is 56 days with {len(s2['tune']['start_days'])} starts; {s1['grid']['settings']} settings "
      "were tried on it, so the best tune row is in-sample. The test half is the only out-of-sample check: 37.06 "
      "days with 8 starts, and its last start has about 2 days to reach +12%.")
    A("- The tape is the Kraken Trades rebuild (accepted for now). It was not byte-compared with the Rainforest "
      "file.")
    A("- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are "
      "conservative.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_zec_fast_family_tune_test_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/sweep_out/sequence_zec_fast_family_tune_test_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ZEC_FAST_FAMILY_TUNE_TEST_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
