"""Checks for the Phase 1 sequence test runner (S3 exit order, S4 timing)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import race_sequence_tests as sqr  # noqa: E402

passed = 0
failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}  {detail}")


def make_bars(n=40, price=100.0):
    O = np.full(n, price, dtype=float)
    H = np.full(n, price, dtype=float)
    L = np.full(n, price, dtype=float)
    C = np.full(n, price, dtype=float)
    return {"SOLUSD": {"O": O, "H": H, "L": L, "C": C}}


STOP_IDX = int(np.argmin(np.abs(sqr.rg.STOP_GRID - 0.05)))


def run_order(bars, t, px, order, hold=5, goal=0.008, trail=None,
              T_end=40, plan=None):
    ent = {"SOLUSD": {"t": np.array([t], dtype=np.int64),
                      "px": np.array([px], dtype=float)}}
    outs, ties, reasons = sqr.build_exits(
        bars, ent, STOP_IDX, 0.05, goal, trail, hold, plan or [], order,
        T_end, ["SOLUSD"])
    return (float(outs["SOLUSD"]["exit_gross"][0, STOP_IDX]),
            int(outs["SOLUSD"]["exit_idx"][0, STOP_IDX]), ties, reasons)


# S3: one bar touches both goal (+0.8%) and stop (-5%).
b = make_bars()
b["SOLUSD"]["O"][1] = 100.0
b["SOLUSD"]["H"][1] = 102.0
b["SOLUSD"]["L"][1] = 94.0
b["SOLUSD"]["C"][1] = 96.0
g_stop, i_stop, ties_stop, r_stop = run_order(b, 0, 100.0, "stop_first")
g_goal, i_goal, ties_goal, r_goal = run_order(b, 0, 100.0, "goal_first")
g_trail, _, _, _ = run_order(b, 0, 100.0, "trail_first")
g_time, _, _, _ = run_order(b, 0, 100.0, "time_first")
check("1.1 stop_first takes -5% on a stop+goal same-bar tie",
      abs(g_stop + 0.05) < 1e-9 and i_stop == 1
      and r_stop.get("stop") == 1, (g_stop, i_stop, r_stop))
check("1.2 goal_first takes +0.8% on the same bar",
      abs(g_goal - 0.008) < 1e-9 and i_goal == 1
      and r_goal.get("goal") == 1, (g_goal, i_goal, r_goal))
check("1.3 tie counter finds one stop+goal same-bar tie",
      ties_stop["stop_and_goal_same_bar"] == 1,
      ties_stop)
check("1.4 trail_first with trail off equals stop_first",
      abs(g_trail - g_stop) < 1e-12, (g_trail, g_stop))
check("1.5 time_first does not change an earlier same-bar stop",
      abs(g_time - g_stop) < 1e-12, (g_time, g_stop))

# S3: stop only hits on the final hold bar.
b2 = make_bars()
b2["SOLUSD"]["O"][3] = 100.0
b2["SOLUSD"]["H"][3] = 100.5
b2["SOLUSD"]["L"][3] = 94.0
b2["SOLUSD"]["C"][3] = 96.0
g2_stop, i2_stop, ties2, _ = run_order(b2, 0, 100.0, "stop_first", hold=3)
g2_time, i2_time, _, r2_time = run_order(b2, 0, 100.0, "time_first", hold=3)
check("2.1 stop_first stops at -5% on the hold-end bar",
      abs(g2_stop + 0.05) < 1e-9 and i2_stop == 3, (g2_stop, i2_stop))
check("2.2 time_first exits at hold-end close (-4%) instead",
      abs(g2_time + 0.04) < 1e-9 and i2_time == 3
      and r2_time.get("time") == 1, (g2_time, i2_time, r2_time))
check("2.3 hold-end stop tie counter is one",
      ties2["stop_on_hold_end_bar"] == 1, ties2)

# S3: trail-first when a trail exists and the same bar hits goal and trail.
b3 = make_bars()
b3["SOLUSD"]["O"][1] = 100.0
b3["SOLUSD"]["H"][1] = 110.0
b3["SOLUSD"]["L"][1] = 99.0
b3["SOLUSD"]["C"][1] = 105.0
g3_goal, _, _, _ = run_order(b3, 0, 100.0, "goal_first", trail=0.02)
g3_trail, _, ties3, r3_trail = run_order(b3, 0, 100.0, "trail_first",
                                        trail=0.02)
check("3.1 goal_first takes goal when trail also hits",
      abs(g3_goal - 0.008) < 1e-9, g3_goal)
check("3.2 trail_first takes the trail exit (min(close, trail stop) = +5%)",
      abs(g3_trail - 0.05) < 1e-9 and r3_trail.get("trail") == 1,
      (g3_trail, r3_trail))
check("3.3 goal+trail same-bar tie is counted",
      ties3["goal_and_trail_same_bar"] == 1, ties3)

# S4: push timing fills from the same valid push bar.
b4 = make_bars(n=30)
b4["SOLUSD"]["O"][5] = 100.0
b4["SOLUSD"]["C"][5] = 101.0
b4["SOLUSD"]["O"][6] = 101.5
b4["SOLUSD"]["C"][6] = 102.2
pushes = {"SOLUSD": (np.array([5], dtype=np.int64),
                     np.array([100.5], dtype=float))}
got = {}
for timing in sqr.S4_TIMINGS:
    e = sqr.entries_for_timing(b4, pushes, timing, 30)
    got[timing] = (int(e["SOLUSD"]["t"][0]), float(e["SOLUSD"]["px"][0]))
check("4.1 push_fill_now fills max(open, level) on push bar",
      got["push_fill_now"] == (5, 100.5), got)
check("4.2 same_bar_close fills close of push bar",
      got["same_bar_close"] == (5, 101.0), got)
check("4.3 next_bar_open fills open of next bar",
      got["next_bar_open"] == (6, 101.5), got)
check("4.4 plus_60s fills close of next bar",
      got["plus_60s"] == (6, 102.2), got)
e_end = sqr.entries_for_timing(b4, pushes, "next_bar_open", 6)
e_end2 = sqr.entries_for_timing(b4, pushes, "same_bar_close", 6)
check("4.5 next-bar timing drops an entry past the unseen end; same-bar keeps it",
      len(e_end["SOLUSD"]["t"]) == 0 and len(e_end2["SOLUSD"]["t"]) == 1,
      (len(e_end["SOLUSD"]["t"]), len(e_end2["SOLUSD"]["t"])))

# Push validity: first bar in the 60-minute window that reaches the level.
b5 = make_bars(n=100)
b5["SOLUSD"]["H"][3] = 100.2
sigs = {"SOLUSD": [(0, 100.0, 0.03)]}
p = sqr.push_candidates(b5, sigs, 1000.0, 0.2, 100, ["SOLUSD"])
check("5.1 push candidate is first bar reaching spx*(1+0.0002+0.0007)",
      int(p["SOLUSD"][0][0]) == 3
      and abs(float(p["SOLUSD"][1][0]) - 100.09) < 1e-9, p)
sigs_late = {"SOLUSD": [(95, 100.0, 0.03)]}
p2 = sqr.push_candidates(b5, sigs_late, 1000.0, 0.2, 100, ["SOLUSD"])
check("5.2 push window clipped at unseen end gives no late entry",
      len(p2["SOLUSD"][0]) == 0, p2)


# Fee-first bar checks.
def tier_rec(trades, mean, h1_t, h1_m, h2_t, h2_m, qmeans, gate=None):
    return {
        "trades": trades,
        "mean_net_pct": mean,
        "gate_pass": (tier_rec_gate(h1_t, h1_m, h2_t, h2_m, qmeans)
                      if gate is None else gate),
        "gate_detail": {
            "half1_trades": h1_t, "half1_mean_net_pct": h1_m,
            "half2_trades": h2_t, "half2_mean_net_pct": h2_m,
            "quarter_means_pct": qmeans,
        },
    }


def tier_rec_gate(h1_t, h1_m, h2_t, h2_m, qmeans, min_half=10):
    return bool(h1_t >= min_half and h1_m > 0 and h2_t >= min_half and h2_m > 0
                and sum(1 for q in qmeans if q > 0) >= 3)


good = {}
for t in ("1k", "10k", "25k", "100k"):
    good[t] = tier_rec(500, 0.05, 250, 0.04, 250, 0.06, [0.03, 0.02, -0.01, 0.10])
a = sqr.assess_fee_first(good)
check("6.1 all-pass variant passes the back-tape fee-first bar but is not promotable",
      a["fee_first_bar_pass"] is True and a["promotable"] is False
      and a["failing_cells"] == []
      and "S8 shuffled control" in a["still_required"], a)
bad_t100 = dict(good)
bad_t100["100k"] = tier_rec(0, 0.0, 0, 0.0, 0, 0.0, [0.0, 0.0, 0.0, 0.0])
a2 = sqr.assess_fee_first(bad_t100)
check("6.2 zero-trade 100k fails the bar",
      a2["fee_first_bar_pass"] is False and "100k.no_trades" in a2["failing_cells"],
      a2)
bad_half = dict(good)
bad_half["1k"] = tier_rec(500, -0.01, 250, 0.04, 250, -0.06,
                          [0.10, 0.10, 0.10, 0.10])
a3 = sqr.assess_fee_first(bad_half)
check("6.3 negative second half fails the bar",
      a3["fee_first_bar_pass"] is False
      and "1k.half2_mean_net_pct<=0" in a3["failing_cells"], a3)
three = {k: v for k, v in good.items() if k != "25k"}
a4 = sqr.assess_fee_first(three)
check("6.4 missing tier fails the all-four-tiers check",
      a4["fee_first_bar_pass"] is False
      and "25k.missing" in a4["failing_cells"], a4)
a5 = sqr.assess_fee_first(good, cost_rt=0.0005)
check("6.5 a cost below the Funded 0.08% round trip fails the cost law",
      a5["fee_first_bar_pass"] is False
      and any(c.startswith("cost_law") for c in a5["failing_cells"]), a5)

# S1, S2, S5, S6, S7, S8 specs: each spec loads and runs on a short slice.
for _test in ("S1", "S2", "S5", "S6", "S7", "S8"):
    _spec = ROOT / "sweep_specs" / f"sequence_{_test}_back.json"
    _ok = False
    _detail = ""
    try:
        _doc = sqr.run_spec(_spec, slice_days=2, tiers=["1k"], shuffles=1,
                            workers=1, quiet=True)
        _ok = bool(_doc.get("short_slice_proof_only")
                   and _test in _doc.get("tests", {})
                   and _doc["tests"][_test].get("variants")
                   and all("1k" in vd.get("tiers", {})
                           for vd in _doc["tests"][_test]["variants"].values()))
        if not _ok:
            _detail = f"bad result for {_test}"
    except Exception as _exc:
        _detail = f"{type(_exc).__name__}: {_exc}"
    check(f"7.{_test} spec loads and runs on short slice", _ok, _detail)

print(f"\nRESULT: {passed} passed, {failed} failed")
sys.exit(0 if failed == 0 else 1)
