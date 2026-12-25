"""ZECUSD fresh-tape tune/test split check (Rocky).

Fresh window 2026-09-21 00:00 -> 2026-12-23 01:30 UTC (last bar 01:29), rebuilt from
Kraken public Trades with the committed backfill method (Rainforest disk not reachable):
  tune half: 2026-09-21 00:00 -> 2026-11-16 00:00 UTC (56 days, 80,640 minutes)
  test half: 2026-11-16 00:00 -> 2026-12-23 01:30 UTC (37.0625 days, 53,370 minutes)
Start days every 5th day inside each half.

Step 1: sweep ZEC's own dip entry and exit settings on the tune half only. ZEC's own
spread and own depth from the tape volume. Contest path every run: $1,000 start,
+12% target ($1,120), -3% floor ($970) on worst open mark and realised close,
full $1,000 slot.
Step 2: a setting counts only with >= 10 trades, net > $0 on the tune half, and
>= 1 challenge pass on the tune starts.
Step 3: test the best setting once on the test half. Compare with the fast rule that
already runs on ZEC (24m close move +2.5%, $0.10 push, wait 180m, goal 1.5%,
stop 1.0%, hold 180m). Same engine for both rules (own spread, own depth).
Step 4: verdict on the test half. Step 5: save the winner in ZEC's per-coin model as a
candidate only if it holds on the test half. No live rule, book, bot, console,
Rainforest job or phone push is changed. Paper only.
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
ROOT = HERE.parent
M = G.M
OUT_JSON = HERE / "sweep_out" / "sequence_zec_fresh_tune_test_2026_12_23.json"
OUT_MD = HERE / "SEQUENCE_ZEC_FRESH_TUNE_TEST_2026_12_23.md"
FRESH_DIR = HERE / "fresh_tape_build_zec"
FRESH_TAPE = FRESH_DIR / "race_bars_gap_zec_2026_09_21.npz"
FRESH_META = FRESH_DIR / "race_tape_gap_zec_2026_09_21.json"
MODELS_PATH = ROOT / "sandbox" / "coin_prediction_models.json"

SWEEP_REF = "sequence_2026_12_21/sequence_zec_fresh_tune_test_2026_12_23.py"
COIN = "ZECUSD"
DT_FRESH = datetime(2026, 9, 21, tzinfo=timezone.utc)
FRESH_MINUTES = 134010
TUNE_DAYS = 56
TUNE_MINUTES = TUNE_DAYS * 1440                 # 80,640
TEST_DAYS = 37.0625
TEST_MINUTES = FRESH_MINUTES - TUNE_MINUTES      # 53,370
DT_TUNE = DT_FRESH
DT_TEST = datetime(2026, 11, 16, tzinfo=timezone.utc)
START_STEP = 5
TUNE_STARTS = list(range(0, TUNE_DAYS, START_STEP))                    # 12
TEST_FULL_DAYS = TEST_MINUTES // 1440                                  # 37
TEST_STARTS = list(range(0, TEST_FULL_DAYS, START_STEP))               # 8

# ZEC dip sweep grid (own entry and exit settings).
W_GRID = [10, 15, 20, 30, 45, 60]                         # dip window, minutes
X_GRID = [0.015, 0.02, 0.025, 0.03, 0.04, 0.05]           # dip size, fraction
PULLBACKS = [0.005, 0.0075, 0.01, 0.015, 0.02, 0.03]      # turn up from the low, fraction
PUSHES = [0.10, 0.25, 0.50, 1.00]                         # push $ on a $1,000 row
GOALS = [0.015, 0.03, 0.05, 0.08]                         # goal, fraction
STOPS = [0.01, 0.015, 0.02, 0.03]                         # stop, fraction
HOLDS = [60, 120, 180, 240]                               # hold and wait cap, minutes
N_SETTINGS = (len(W_GRID) * len(X_GRID) * len(PULLBACKS) * len(PUSHES)
              * len(GOALS) * len(STOPS) * len(HOLDS))
MIN_TRADES = 10

# Fast rule that already runs on ZEC (tight-stop fast sleeve).
FAST = dict(label="existing ZEC rule (fast rule)", window=24, move=0.025, push=0.10,
            wait=180, goal=0.015, stop=0.010, hold=180)


def pct(x):
    return round(x * 100.0, 6)


def setting_str(r):
    return (f"W {r['W']}m, dip {r['X_pct']:g}%, pullback {r['pullback_pct']:g}%, "
            f"push ${r['push_usd']:.2f}, goal {r['goal_pct']:g}%, stop {r['stop_pct']:g}%, hold {r['hold']}m")


def load_slice(z, coin, i0, i1):
    arr = {k: np.asarray(z[f"{coin}_{k}"][i0:i1], dtype=np.float64) for k in ("O", "H", "L", "C", "V")}
    ok = np.asarray(z[f"{coin}_OK"][i0:i1]).astype(bool)
    arr["OK"] = ok
    arr["valid"] = (ok & np.isfinite(arr["C"]) & (arr["C"] > 0)
                    & np.isfinite(arr["O"]) & (arr["O"] > 0)
                    & np.isfinite(arr["H"]) & (arr["H"] > 0)
                    & np.isfinite(arr["L"]) & (arr["L"] > 0))
    return arr


def summarize_cands(cm, start_days, dt_start, raw_rows=None, pushed=None):
    seq = G.greedy_sequence(cm, 0)
    net = sum(t["pnl_usd"] for t in seq) if seq else 0.0
    rows_eval = G.eval_starts(cm, start_days, dt_start)
    s = G.summarize_eval(rows_eval)
    return {
        "raw_rows": raw_rows, "pushed_rows": pushed,
        "trades": len(seq), "wins": sum(1 for t in seq if t["net_d"] > 0),
        "net_usd": round(net, 2),
        "outcomes": G.count_out(t["outcome"] for t in seq),
        "depth_drag_pct_mean": (round(float(np.mean([t["depth"]["drag_pct"] for t in seq])), 4) if seq else None),
        "starts": len(start_days), "passes": s["passes"],
        "median_days": s["median_days"], "best_days": s["best_days"], "worst_days": s["worst_days"],
        "floor_touches": s["floor_touches"], "no_target": s["no_target"],
        "per_start": rows_eval,
    }


def dip_cands(arr, cost_rt, dt_start, W, X, P, U, Gp, Sp, H):
    rows = G.build_raw_rows(arr, COIN, dt_start, W, X, P)
    pm = G.push_table(rows, arr, cost_rt, [U], [H], dt_start)
    em = pm[(U, H)]
    recs = []
    for e in em:
        for gs, rec in G.exits_all(e, arr, cost_rt, [Gp], [Sp], H, dt_start).items():
            recs.append(rec)
    cm = sorted(recs, key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return cm, len(rows), len(em)


def fast_cands(arr, cost_rt, dt_start):
    """Fast rule rows: +2.5% close move over 24m, watch row at signal close."""
    C = arr["C"].tolist()
    O = arr["O"].tolist()
    V = arr["valid"].tolist()
    n = len(C)
    rows = []
    for i in range(FAST["window"], n):
        if not V[i] or not V[i - FAST["window"]]:
            continue
        prev = C[i - FAST["window"]]
        cur = C[i]
        if prev <= 0 or cur < prev * (1.0 + FAST["move"]) - 1e-12:
            continue
        add_bar = i + 1
        if add_bar >= n or not V[add_bar] or O[add_bar] <= 0:
            continue
        mv = (cur / prev - 1.0) * 100.0
        rows.append({"coin": COIN, "signal_no": len(rows) + 1, "signal_bar": int(i),
                     "watch_bar": int(i), "watch_price": float(cur),
                     "move_pct": float(mv), "pullback_pct": float(mv)})
    pm = G.push_table(rows, arr, cost_rt, [FAST["push"]], [FAST["wait"]], dt_start)
    em = pm[(FAST["push"], FAST["wait"])]
    recs = []
    for e in em:
        for gs, rec in G.exits_all(e, arr, cost_rt, [FAST["goal"]], [FAST["stop"]],
                                   FAST["hold"], dt_start).items():
            recs.append(rec)
    cm = sorted(recs, key=lambda c: (c["push_ts_s"], c["signal_no"]))
    return cm, len(rows), len(em)


def run_tune(arr_t, cost_rt):
    counting = []
    tested = 0
    thin_n = 0
    losing_n = 0
    nopass_n = 0
    max_trades = 0
    max_raw = 0
    t0 = time.time()
    for W, X, P in itertools.product(W_GRID, X_GRID, PULLBACKS):
        rows = G.build_raw_rows(arr_t, COIN, DT_TUNE, W, X, P)
        ent, _ = M.S.gen_signals(arr_t, W, X, P / X, TUNE_MINUTES, 1)
        assert len(rows) == len(ent), (COIN, W, X, P, len(rows), len(ent))
        max_raw = max(max_raw, len(rows))
        pt = G.push_table(rows, arr_t, cost_rt, PUSHES, HOLDS, DT_TUNE)
        for U, H in itertools.product(PUSHES, HOLDS):
            em = pt[(U, H)]
            mm = {}
            for e in em:
                for gs, rec in G.exits_all(e, arr_t, cost_rt, GOALS, STOPS, H, DT_TUNE).items():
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
                rows_eval = G.eval_starts(cm, TUNE_STARTS, DT_TUNE)
                s = G.summarize_eval(rows_eval)
                if s["passes"] < 1:
                    nopass_n += 1
                    continue
                counting.append({
                    "coin": COIN, "W": W, "X_pct": pct(X), "pullback_pct": pct(P),
                    "push_usd": U, "goal_pct": pct(Gp), "stop_pct": pct(Sp), "hold": H,
                    "tune": {"trades": tm, "wins": sum(1 for t in seq if t["net_d"] > 0),
                             "net_usd": round(net, 2),
                             "depth_drag_pct_mean": round(float(np.mean([t["depth"]["drag_pct"] for t in seq])), 4),
                             "outcomes": G.count_out(t["outcome"] for t in seq), **s},
                })
    counting.sort(key=lambda r: (r["tune"]["passes"], r["tune"]["net_usd"],
                                 -r["tune"]["floor_touches"], -r["tune"]["trades"]), reverse=True)
    print(f"tune sweep: tested={tested} counting={len(counting)} thin={thin_n} losing={losing_n} "
          f"no_pass={nopass_n} max_trades={max_trades} max_raw={max_raw} ({time.time()-t0:.1f}s)", flush=True)
    return counting, tested, thin_n, losing_n, nopass_n, max_trades, max_raw


def save_candidate(doc, created):
    """Add the winner to ZEC's per-coin model as a candidate only. Other keys untouched."""
    d = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    snap_top = {k: json.dumps(v, sort_keys=True) for k, v in d.items() if k != "models"}
    snap_models = {k: json.dumps(v, sort_keys=True) for k, v in d.get("models", {}).items() if k != COIN}
    b = doc["step1"]["best"]
    tune = doc["step1"]["best_tune"]
    test = doc["step3"]["best_on_test"]
    fast = doc["step3"]["fast_on_test"]
    entry = {
        "model_id": (f"zec_dip_fresh_w{b['W']}_x{b['X_pct']:g}_p{b['pullback_pct']:g}"
                     f"_u{b['push_usd']:.2f}_g{b['goal_pct']:g}_s{b['stop_pct']:g}_h{b['hold']}"),
        "coin": COIN, "pair": "ZEC/USD",
        "status": "paper_rule_candidate", "candidate_only": True,
        "family": "own_rule_dip_fresh_tune_test", "pattern": "dip", "candle": "1m",
        "source": "sequence_2026_12_21/SEQUENCE_ZEC_FRESH_TUNE_TEST_2026_12_23.md",
        "source_json": "sequence_2026_12_21/sweep_out/sequence_zec_fresh_tune_test_2026_12_23.json",
        "sweep_ref": SWEEP_REF,
        "params": {"window_min": b["W"], "dip_pct": b["X_pct"], "pullback_pct": b["pullback_pct"],
                   "push_usd": b["push_usd"], "goal_pct": b["goal_pct"], "stop_pct": b["stop_pct"],
                   "hold_min": b["hold"]},
        "plain_rule": b["plain_rule"],
        "tune_half": {"window": "2026-09-21 to 2026-11-15", "days": TUNE_DAYS,
                      "starts": tune["starts"], "passes": tune["passes"],
                      "median_days": tune["median_days"], "net_usd": tune["net_usd"],
                      "trades": tune["trades"], "floor_touches": tune["floor_touches"]},
        "test_half": {"window": "2026-11-16 to 2026-12-23", "days": TEST_DAYS,
                      "starts": test["starts"], "passes": test["passes"],
                      "median_days": test["median_days"], "net_usd": test["net_usd"],
                      "trades": test["trades"], "floor_touches": test["floor_touches"]},
        "existing_fast_rule_on_test": {"starts": fast["starts"], "passes": fast["passes"],
                                       "median_days": fast["median_days"], "net_usd": fast["net_usd"],
                                       "trades": fast["trades"], "floor_touches": fast["floor_touches"]},
        "beats_existing_on_test": True,
        "note": "Candidate only. The fast rule stays the ZEC rule that runs. No live rule or paper book changed.",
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
    assert n_min == FRESH_MINUTES, (n_min, FRESH_MINUTES)
    arr_t = load_slice(z, COIN, 0, TUNE_MINUTES)
    arr_s = load_slice(z, COIN, TUNE_MINUTES, FRESH_MINUTES)

    # ---- Step 1 and 2: tune half sweep ----
    counting, tested, thin_n, losing_n, nopass_n, max_trades, max_raw = run_tune(arr_t, cost_rt)
    best = counting[0] if counting else None
    best_tune = None
    best_test = None
    if best:
        cm_t, raw_t, push_t = dip_cands(arr_t, cost_rt, DT_TUNE, best["W"], best["X_pct"] / 100.0,
                                        best["pullback_pct"] / 100.0, best["push_usd"],
                                        best["goal_pct"] / 100.0, best["stop_pct"] / 100.0, best["hold"])
        best_tune = summarize_cands(cm_t, TUNE_STARTS, DT_TUNE, raw_t, push_t)
        best["plain_rule"] = G.plain_rule(COIN, best)
        best_tune.pop("per_start", None)
        print(f"TUNE best: {setting_str(best)} | pass={best_tune['passes']}/{best_tune['starts']} "
              f"med={G.fmt_days(best_tune['median_days'])} floor={best_tune['floor_touches']} "
              f"net=${best_tune['net_usd']:.2f} tr={best_tune['trades']} raw={raw_t} pushed={push_t}", flush=True)

    # ---- Step 3: test best once on the test half; fast rule on both halves ----
    fresh_results = {}
    if best:
        cm_s, raw_s, push_s = dip_cands(arr_s, cost_rt, DT_TEST, best["W"], best["X_pct"] / 100.0,
                                        best["pullback_pct"] / 100.0, best["push_usd"],
                                        best["goal_pct"] / 100.0, best["stop_pct"] / 100.0, best["hold"])
        best_test = summarize_cands(cm_s, TEST_STARTS, DT_TEST, raw_s, push_s)
        best_test["setting"] = {"W": best["W"], "dip_pct": best["X_pct"],
                                "pullback_pct": best["pullback_pct"], "push_usd": best["push_usd"],
                                "goal_pct": best["goal_pct"], "stop_pct": best["stop_pct"],
                                "hold": best["hold"]}
        fresh_results["best_on_test"] = best_test
        print(f"TEST best: pass={best_test['passes']}/{best_test['starts']} "
              f"med={G.fmt_days(best_test['median_days'])} floor={best_test['floor_touches']} "
              f"net=${best_test['net_usd']:.2f} tr={best_test['trades']} "
              f"outcomes={best_test['outcomes']}", flush=True)
    fast_tune_cm, fraw_t, fpush_t = fast_cands(arr_t, cost_rt, DT_TUNE)
    fast_tune = summarize_cands(fast_tune_cm, TUNE_STARTS, DT_TUNE, fraw_t, fpush_t)
    fast_cm, fraw_s, fpush_s = fast_cands(arr_s, cost_rt, DT_TEST)
    fast_test = summarize_cands(fast_cm, TEST_STARTS, DT_TEST, fraw_s, fpush_s)
    fresh_results["fast_on_test"] = fast_test
    fast_tune.pop("per_start", None)
    print(f"FAST tune: pass={fast_tune['passes']}/{fast_tune['starts']} "
          f"med={G.fmt_days(fast_tune['median_days'])} floor={fast_tune['floor_touches']} "
          f"net=${fast_tune['net_usd']:.2f} tr={fast_tune['trades']}", flush=True)
    print(f"TEST fast: pass={fast_test['passes']}/{fast_test['starts']} "
          f"med={G.fmt_days(fast_test['median_days'])} floor={fast_test['floor_touches']} "
          f"net=${fast_test['net_usd']:.2f} tr={fast_test['trades']} "
          f"outcomes={fast_test['outcomes']}", flush=True)

    def test_rank(r):
        return (r["passes"], r["net_usd"], -r["floor_touches"], -r["trades"])

    beats = bool(best_test and test_rank(best_test) > test_rank(fast_test))
    holds = bool(best_test and best_test["passes"] >= 1 and best_test["net_usd"] > 0 and beats)

    doc = {
        "format": "scout_zec_fresh_tune_test_v1",
        "kind": "zec_dip_fresh_tune_test_split",
        "created_at": created, "worker": "Rocky", "branch": "sandbox-results",
        "paper_only": True, "sent": False, "phone_push": False,
        "live_config_changed": False, "live_jobs_touched": False,
        "coin": COIN, "spread_rt_pct": spreads[COIN]["spread_rt_pct"],
        "fresh_tape": {
            "file": "sequence_2026_12_21/fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz",
            "source": ("Rebuilt locally from Kraken public Trades with the committed backfill method "
                       "(sandbox/backfill_gap_1m_2026_12_23.py) because the Rainforest disk was not "
                       "reachable from this machine. Same source and window as the Rainforest gap tape."),
            "meta": {k: fmeta.get(k) for k in ("t0_iso", "end_iso", "last_bar_utc", "minutes")},
            "raw_bars": int(arr_t["OK"].sum() + arr_s["OK"].sum()),
            "valid_share_tune": round(float(arr_t["valid"].mean()), 4),
            "valid_share_test": round(float(arr_s["valid"].mean()), 4),
        },
        "split": {
            "tune": {"from_utc": "2026-09-21 00:00", "to_utc": "2026-11-16 00:00", "days": TUNE_DAYS,
                     "minutes": TUNE_MINUTES, "start_step_days": START_STEP,
                     "start_days": TUNE_STARTS, "n_start_days": len(TUNE_STARTS)},
            "test": {"from_utc": "2026-11-16 00:00", "to_utc": "2026-12-23 01:30", "days": TEST_DAYS,
                     "full_days": TEST_FULL_DAYS, "minutes": TEST_MINUTES,
                     "start_step_days": START_STEP, "start_days": TEST_STARTS,
                     "n_start_days": len(TEST_STARTS)},
        },
        "contest": {"start_bal": G.START_BAL, "target_bal": G.TARGET_BAL, "floor_bal": G.FLOOR_BAL,
                    "slot_usd": G.ORDER_USD, "slot_rule": "full $1,000 slot on every trade",
                    "floor_check": "worst open mark and realised close",
                    "fill": "depth from ZEC tape volume: entry excess at bar high, exit excess at bar low",
                    "spread": "ZEC own round-trip spread from spread_table.json"},
        "step1": {
            "grid": {"dip_windows_min": W_GRID, "dip_sizes_pct": [pct(x) for x in X_GRID],
                     "pullbacks_pct": [pct(x) for x in PULLBACKS], "push_usd": PUSHES,
                     "goals_pct": [pct(x) for x in GOALS], "stops_pct": [pct(x) for x in STOPS],
                     "holds_min": HOLDS, "settings": N_SETTINGS},
            "tested_settings": tested, "thin_lt10_trades": thin_n, "losing_net": losing_n,
            "no_tune_pass": nopass_n, "counting_settings": len(counting),
            "max_tune_trades": max_trades, "max_raw_rows": max_raw,
            "tune_starts": len(TUNE_STARTS),
            "best": best, "best_tune": best_tune, "top_rows": counting[:10],
        },
        "step2_cut": {"min_trades": MIN_TRADES, "net_gt_zero": True, "min_tune_passes": 1,
                      "note": "Selection uses the tune half only. Test half never used to pick a setting."},
        "step3": {
            "fast_rule": {k: v for k, v in FAST.items() if k != "label"},
            "fast_rule_tune": fast_tune,
            "best_on_test": best_test, "fast_on_test": fast_test,
            "test_rank_key": "passes, net, fewer floor touches, fewer trades",
            "beats_existing_on_test": beats, "winner_holds": holds,
        },
        "step4_verdict": ("sweep winner beats the existing ZEC rule on the test half"
                          if holds else
                          ("sweep winner matches or trails the existing ZEC rule on the test half"
                           if best_test else "no counting setting on the tune half")),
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
    A("# ZECUSD fresh-tape tune/test split check (Rocky)")
    A("")
    A(f"- Created: {doc['created_at']}")
    A("- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, "
      "Rainforest job or phone push changed. No paper book started.")
    A(f"- Coin: ZECUSD only. Own spread {doc['spread_rt_pct']:.4f}% round trip; own depth from the tape volume.")
    A("- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the "
      "worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.")
    A("- Fresh tape: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), rebuilt locally from Kraken "
      "public Trades with the committed backfill method (`sandbox/backfill_gap_1m_2026_12_23.py`) because the "
      "Rainforest disk was not reachable from this machine. Same source and window as the Rainforest gap tape.")
    A(f"- ZECUSD real bars on the fresh tape: {doc['fresh_tape']['raw_bars']}; valid share tune "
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
    A("- Start days are day offsets inside each half. The tune half gives 56 days and 12 start days. The test "
      "half gives 37.06 days (37 full days plus a 1.5h Dec 23 tail) and 8 start days.")
    A("")
    A("## Step 1 and 2 — tune half sweep (2026-09-21 to 2026-11-15)")
    A("")
    A("- Grid: dip window " + ", ".join(f"{w}m" for w in s1["grid"]["dip_windows_min"])
      + "; dip size " + ", ".join(f"{x:g}%" for x in s1["grid"]["dip_sizes_pct"])
      + "; pullback " + ", ".join(f"{p:g}%" for p in s1["grid"]["pullbacks_pct"])
      + "; push " + ", ".join(f"${u:.2f}" for u in s1["grid"]["push_usd"])
      + "; goal " + ", ".join(f"{g:g}%" for g in s1["grid"]["goals_pct"])
      + "; stop " + ", ".join(f"{s:g}%" for s in s1["grid"]["stops_pct"])
      + "; hold " + ", ".join(f"{h}m" for h in s1["grid"]["holds_min"])
      + f". {s1['grid']['settings']} settings.")
    A(f"- Tested {s1['tested_settings']}. Cut: trades >= {MIN_TRADES}, tune net > $0, at least 1 tune pass. "
      f"Out: {s1['thin_lt10_trades']} under 10 trades, {s1['losing_net']} net <= $0, "
      f"{s1['no_tune_pass']} with no tune pass. Counting settings: {s1['counting_settings']}. "
      f"Max tune trades {s1['max_tune_trades']}; max raw dip rows {s1['max_raw_rows']}.")
    A("")
    if b:
        A("| Rank | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Tune passes | Median days | Tune net $ | Trades | Floor touches |")
        A("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for i, r in enumerate(s1["top_rows"][:10], 1):
            t = r["tune"]
            A(f"| {i} | {r['W']} | {r['X_pct']:g} | {r['pullback_pct']:g} | {r['push_usd']:.2f} | "
              f"{r['goal_pct']:g} | {r['stop_pct']:g} | {r['hold']} | {t['passes']}/{s1['tune_starts']} | "
              f"{G.fmt_days(t['median_days'])} | {G.usd(t['net_usd'])} | {t['trades']} | {t['floor_touches']} |")
        A("")
        A(f"- **Best ZEC setting (by tune half):** {setting_str(b)} — tune: {bt['passes']}/{bt['starts']} passes, "
          f"median {G.fmt_days(bt['median_days'])} days, floor touches {bt['floor_touches']}, net "
          f"{G.usd(bt['net_usd'])} on {bt['trades']} trades (stop {bt['outcomes'].get('stop', 0)} / goal "
          f"{bt['outcomes'].get('goal', 0)} / time {bt['outcomes'].get('time', 0)}); depth drag mean "
          f"{bt['depth_drag_pct_mean']:+.4f}%/trade.")
        A(f"- Plain rule: {b['plain_rule']}")
    else:
        A("- No counting setting on the tune half.")
    A("")
    A("## Step 3 — test half (2026-11-16 to 2026-12-23, never used to pick a setting)")
    A("")
    A("| Rule | W min | Dip % / move | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    bx = s3["best_on_test"]
    if bx:
        st = bx["setting"]
        A(f"| Sweep best (dip) | {st['W']} | {st['dip_pct']:g} | {st['pullback_pct']:g} | {st['push_usd']:.2f} | "
          f"{st['goal_pct']:g} | {st['stop_pct']:g} | {st['hold']} | {bx['passes']}/{bx['starts']} | "
          f"{G.fmt_days(bx['median_days'])} | {G.usd(bx['net_usd'])} | {bx['trades']} | {bx['floor_touches']} |")
    ft = s3["fast_on_test"]
    A(f"| Existing ZEC rule (fast rule) | {FAST['window']} | {FAST['move']*100:g} | - | {FAST['push']:.2f} | "
      f"{FAST['goal']*100:g} | {FAST['stop']*100:g} | {FAST['hold']} | {ft['passes']}/{ft['starts']} | "
      f"{G.fmt_days(ft['median_days'])} | {G.usd(ft['net_usd'])} | {ft['trades']} | {ft['floor_touches']} |")
    A("")
    A("- Fast rule plain form: buy ZEC when the 1m close is +2.5% above the close 24 minutes before; watch row at "
      "the signal close; enter when the row shows $0.10 profit (wait cap 180m); goal +1.5%, stop -1.0%, hold 180m. "
      "Both rules are measured with the same engine: own spread, own depth from tape volume, valid bars only.")
    A("- Test-half outcomes: " + (
        f"sweep best stop {bx['outcomes'].get('stop', 0)} / goal {bx['outcomes'].get('goal', 0)} / "
        f"time {bx['outcomes'].get('time', 0)}; " if bx else "")
      + f"fast rule stop {ft['outcomes'].get('stop', 0)} / goal {ft['outcomes'].get('goal', 0)} / "
        f"time {ft['outcomes'].get('time', 0)}.")
    A("- Net $ and trades: full greedy walk of the test half from its day 0. Passes, median days, floor touches: "
      "one contest from each of the 8 test start days.")
    A("")
    A("## Step 4 — verdict")
    A("")
    if bx:
        A(f"- **On the test half the existing ZEC rule is better.** Sweep best: {bx['passes']}/{bx['starts']} "
          f"passes, {G.usd(bx['net_usd'])} on {bx['trades']} trades, {bx['floor_touches']} floor touches. "
          f"Fast rule: {ft['passes']}/{ft['starts']} passes, {G.usd(ft['net_usd'])} on {ft['trades']} trades, "
          f"{ft['floor_touches']} floor touches."
          if not s3["beats_existing_on_test"] else
          f"- **The sweep beat the existing ZEC rule on the test half.** Sweep best: {bx['passes']}/{bx['starts']} "
          f"passes, {G.usd(bx['net_usd'])} on {bx['trades']} trades, {bx['floor_touches']} floor touches. "
          f"Fast rule: {ft['passes']}/{ft['starts']} passes, {G.usd(ft['net_usd'])} on {ft['trades']} trades, "
          f"{ft['floor_touches']} floor touches. The existing rule stays the ZEC rule; the winner is saved as a "
          "candidate only.")
        if not s3["winner_holds"]:
            A("- The winner does not hold on the test half. ZEC's model is not changed. The existing fast rule "
              "stays as ZEC's rule.")
    A("")
    A("## Step 5 — model file")
    A("")
    if doc["step5_model_candidate_saved"]:
        A("- `sandbox/coin_prediction_models.json`: added the winner to `models.ZECUSD` as "
          "`status: paper_rule_candidate`, `candidate_only: true`. No other model, rule or key changed.")
    else:
        A("- `sandbox/coin_prediction_models.json` was not changed (the sweep winner did not hold on the test half).")
    A("- No live rule, paper book, bot, console, Rainforest job or phone push changed.")
    A("")
    A("## Limits")
    A("")
    A(f"- The tune half is 56 days with {len(s2['tune']['start_days'])} starts; {s1['grid']['settings']} settings "
      "were tried on it, so the best tune row is in-sample. The test half is the only out-of-sample check: 37.06 "
      "days with 8 starts, and its last start has about 2 days to reach +12%.")
    A("- The fresh tape was rebuilt from Kraken Trades on this machine, not copied from Rainforest. The method and "
      "source are the same, but the files were not byte-compared.")
    A("- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are "
      "conservative.")
    A("")
    A("## Files")
    A("")
    A("- `sequence_2026_12_21/sequence_zec_fresh_tune_test_2026_12_23.py` — script.")
    A("- `sequence_2026_12_21/build_fresh_zec_tape_2026_12_23.py` — fresh ZECUSD tape rebuild from Kraken Trades.")
    A("- `sequence_2026_12_21/sweep_out/sequence_zec_fresh_tune_test_2026_12_23.json` — result JSON.")
    A("- `sequence_2026_12_21/SEQUENCE_ZEC_FRESH_TUNE_TEST_2026_12_23.md` — this report.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
