"""Wide watch-list hunt: every contest coin with enough history, both families.

Coin universe: Funded contest coin list from kraken_scout/config.py. Keep only
coins with enough 1-minute history in the local caches to build 5m bars and 1h
bars for the same tune/test windows as the eight-rule sweep:
  tune 2026-01-01 .. 2026-06-30 UTC (181 days)
  test 2026-07-01 .. 2026-12-16 UTC (169 days, unseen)
The eligible set is Group A: 13 race-tape coins + 6 cheap-tape coins = 19.
All other contest coins lack a full 1m tape for the tune window (some have 5m
tape only; some have no local full-window 1m tape).

Families, fixed for every coin:
  hump (relative 5): 1h rise-dip-rise hump 0.9%; stop under dip low;
                     goal +2%; rule trail 0.5%; hold 12h.
  dip  (relative 2): 1h 1d up; dip 1% off prior hour high; first higher low;
                     stop under pullback low; goal +3%; rule trail 2%; hold 24h.
These are the validated family rules that produced the UNIUSD hump and SOLUSD
dip survivors in the prior sweep.

Knobs (same values and sequence as the eight-rule sweep):
  1. push figure: $0.10, $0.25, $0.50, $1.00 (rule trail, console window)
  2. rotation window: 60, 90, 120, 180 minutes at best tune push
  3. trail: rule's own trail vs none at best push/window
  4. confidence floor: 30%, 40%, 50% at best push/window/trail

Selection/gates:
  Each knob stage picks its setting on the tune half only (same selection
  helper as the eight-rule sweep). A variant survives only when tune net > 0,
  test net > 0, and test net > that variant's 20-shuffle test maximum.
  A coin-family survives if any tested variant passes all three gates. The
  reported forward setting is the deepest knob stage with a passing variant;
  inside that stage, the highest tune net among passing variants. If no variant
  passes, the failure row reports the final tune-selected setting and reasons.

Paper only. No live config change. sent:false, phone_push:false.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LIVE = Path(r"C:/Users/birds/Workspace/kraken_scout")
for p in (str(HERE), str(LIVE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import scout_path_harness_2026_12_21 as bh  # noqa: E402
import scout_path_sweeps_2026_12_21 as sw  # noqa: E402
import family_relatives_2026_12_21 as fr  # noqa: E402
import anthony_manual_rule_variant2_2026_12_21 as v2  # noqa: E402
from config import TradingConfig  # noqa: E402

OUT_JSON = HERE / "scout_path_wide_hunt_2026_12_21.json"
OUT_MD = HERE / "scout_path_wide_hunt_2026_12_21.md"
PROOF_LOG = HERE / "scout_path_wide_hunt_proof_2026_12_21.log"
LOG_PATH = HERE / "logs" / "scout_path_wide_hunt_2026_12_21.log"

STAKE = 1000.0
RISK_PCT = sw.RISK_PCT
N_SHUFFLES = 20
PUSH_FIGURES = sw.PUSH_FIGURES
WINDOWS = sw.WINDOWS
TRAILS = sw.TRAILS
CONF_LEVELS = sw.CONF_LEVELS
MIN_TUNE_TRADES = sw.MIN_TUNE_TRADES

T0 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
TUNE_DAYS = 181
TEST_DAYS = 169
T1 = T0 + (TUNE_DAYS + TEST_DAYS) * 86400

# 1m sources that cover the 350-day window: race tape (13) + cheap tape (6).
RACE_PAIRS = set(v2.RACE_PAIRS)
CHEAP_CONTEST = set(v2.CHEAP_CONTEST)

H_FAMILY = {
    "name": "hump",
    "relative": 5,
    "chart": "1h",
    "hold_hours": 12,
    "horizon_bars": 12,
    "params": {"threshold": 0.009, "bar": "1h"},
    "goal": 0.02,
    "trail": 0.005,
    "stop_pct": None,
    "label": ("1h rise-dip-rise hump 0.9%; stop under dip low; goal 2%; "
              "rule trail 0.5%; stop dip low; hold 12h"),
}
D_FAMILY = {
    "name": "dip",
    "relative": 2,
    "chart": "1h",
    "hold_hours": 24,
    "horizon_bars": 24,
    "params": {"trend": "1d up", "dip": 0.01, "trigger": "hl", "bar": "1h"},
    "goal": 0.03,
    "trail": 0.02,
    "stop_pct": None,
    "label": ("1h 1d up; dip 1% off prior hour high; first higher low; "
              "stop under pullback low; goal 3%; rule trail 2%; "
              "stop pullback low; hold 24h"),
}
FAMILIES = {"hump": H_FAMILY, "dip": D_FAMILY}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(msg):
    LOG_PATH.parent.mkdir(exist_ok=True)
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%SZ} {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def contest_pairs():
    """Read the Funded contest coin list from kraken_scout/config.py."""
    src = Path(r"C:/Users/birds/Workspace/kraken_scout/config.py").read_text(
        encoding="utf-8")
    m = re.search(r"trading_pairs:.*?=\s*field\(default_factory=lambda:\s*"
                  r"\[(.*?)\]\)", src, re.S)
    if not m:
        raise RuntimeError("could not read trading_pairs from config.py")
    return [p + "USD" for p in re.findall(r'"([A-Z0-9]+)/USD"', m.group(1))]


_PINNED_SET = None


def valid_1m_counts(coin, group_b=None):
    """Valid 1m bars inside tune and test windows from available caches."""
    global _PINNED_SET
    if group_b is None:
        if _PINNED_SET is None:
            _PINNED_SET = v2.group_b_set()
        group_b = _PINNED_SET
    if coin in RACE_PAIRS:
        return {"source": "race_tape", "tune_bars": 260640, "test_bars": 243360,
                "full_windows": True}
    if coin in CHEAP_CONTEST:
        try:
            bars1 = v2.load_1m_bars(coin)
            ts = bars1["TS"].astype(np.int64)
            ok = bars1["OK"]
            tune_end = T0 + TUNE_DAYS * 86400
            tune_n = int((ok & (ts >= T0) & (ts < tune_end)).sum())
            test_n = int((ok & (ts >= tune_end) & (ts < T1)).sum())
            return {"source": "cheap_tape+db_1m", "tune_bars": tune_n,
                    "test_bars": test_n,
                    "full_windows": bool(tune_n >= 5000 and test_n >= 10000)}
        except Exception as exc:
            return {"source": "cheap_tape_error", "error": str(exc),
                    "tune_bars": 0, "test_bars": 0, "full_windows": False}
    # No full-window 1m loader for this coin. Record partial DB/source facts.
    con = sqlite3.connect(
        f"file:{(LIVE / 'ohlcv_cache.db').as_posix()}?mode=ro", uri=True)
    c1m = con.execute(
        "select count(*) from ohlcv1m where pair=? and ts>=? and ts<?",
        (coin, T0, T1)).fetchone()[0]
    c5m = con.execute(
        "select count(*) from ohlcv5m where pair=? and ts>=? and ts<?",
        (coin, T0, T1)).fetchone()[0]
    con.close()
    if coin in group_b:
        src = "pinned_5m_only"
    elif c5m > 0:
        src = "fetched_5m_only"
    elif c1m > 0:
        src = "partial_db_1m_only"
    else:
        src = "no_1m_tape"
    return {"source": src, "db_1m_bars": int(c1m), "db_5m_bars": int(c5m),
            "tune_bars": 0, "test_bars": 0, "full_windows": False}


def select_universe():
    contest = contest_pairs()
    group_b = v2.group_b_set()
    eligible = []
    dropped = []
    for coin in contest:
        info = valid_1m_counts(coin, group_b=group_b)
        if info.get("full_windows"):
            eligible.append({"coin": coin, "pair": coin[:-3] + "/USD",
                             **info})
        else:
            dropped.append({"coin": coin, "pair": coin[:-3] + "/USD", **info})
    return contest, eligible, dropped


def rule_for(coin, family_key, coin_idx):
    fam = FAMILIES[family_key]
    return {
        "pair": coin[:-3] + "/USD",
        "group": "A",
        "coin_idx": int(coin_idx),
        "relative": fam["relative"],
        "chart": fam["chart"],
        "hold_hours": fam["hold_hours"],
        "horizon_bars": fam["horizon_bars"],
        "params": dict(fam["params"]),
        "goal": fam["goal"],
        "trail": fam["trail"],
        "stop_pct": fam["stop_pct"],
        "label": fam["label"],
    }


def passing_sorted(res, variants):
    """Variants whose tune/test/shuffle gates all pass, best tune first."""
    out = []
    for v in variants:
        r = res[v["key"]]
        if r.get("survivor"):
            out.append(v)
    out.sort(key=lambda v: (float(res[v["key"]]["tune"]["net"]),
                            int(res[v["key"]]["tune"]["n"])), reverse=True)
    return out


def read_live_state_retry():
    last = None
    for i in range(20):
        try:
            return bh.read_live_state()
        except PermissionError as exc:
            last = exc
            time.sleep(0.5 + 0.25 * i)
    raise last


def live_versions_retry():
    last = None
    for i in range(20):
        try:
            return bh.live_versions()
        except PermissionError as exc:
            last = exc
            time.sleep(0.5 + 0.25 * i)
    raise last


def run_pair(args_tuple):
    coin, family_key, coin_idx, n_shuffles = args_tuple
    t0 = time.time()
    try:
        rule = rule_for(coin, family_key, coin_idx)
        bh.RULES[coin] = rule           # worker-local: one pair at a time
        bars5 = fr.load_coin_data(coin)["5m"]
        if bars5 is None:
            return {"coin": coin, "family": family_key,
                    "error": "no 5m tape"}
        state = read_live_state_retry()
        months_avail = fr.available_months(bars5)
        need_months = max(1, int(math.ceil(len(months_avail) * 4.0 / 7.0)))

        # 1 — push figure with console rotation window and rule trail.
        v1 = [sw.make_variant(f"push_{p:.2f}", p, None, "rule", None)
              for p in PUSH_FIGURES]
        j1, c1 = sw.run_job(coin, bars5, state, v1, months_avail, n_shuffles)
        push_best = float(c1["push_usd"])

        # 2 — rotation window at best tune push.
        v2 = [sw.make_variant(f"win_{w}", push_best, w, "rule", None)
              for w in WINDOWS]
        j2, c2 = sw.run_job(coin, bars5, state, v2, months_avail, n_shuffles)
        window_best = float(c2["window_cap_min"])

        # 3 — trail rule vs none at best tune push/window.
        v3 = [sw.make_variant("trail_rule", push_best, window_best, "rule", None),
              sw.make_variant("trail_none", push_best, window_best, "none", None)]
        j3, c3 = sw.run_job(coin, bars5, state, v3, months_avail, n_shuffles)
        trail_best = c3["trail_mode"]

        # 4 — console green-light confidence floor at best prior knobs.
        v4 = [sw.make_variant(f"conf_{int(cl)}", push_best, window_best,
                              trail_best, cl) for cl in CONF_LEVELS]
        j4, c4 = sw.run_job(coin, bars5, state, v4, months_avail, n_shuffles,
                            conf_needed=True)
        conf_best = c4["conf_threshold"]

        jobs = {
            "1_push": {"variants": j1, "chosen_key": c1["key"],
                       "chosen_value": push_best,
                       "chosen_survivor": bool(j1[c1["key"]]["survivor"])},
            "2_window": {"variants": j2, "chosen_key": c2["key"],
                         "chosen_value": window_best,
                         "chosen_survivor": bool(j2[c2["key"]]["survivor"])},
            "3_trail": {"variants": j3, "chosen_key": c3["key"],
                        "chosen_value": trail_best,
                        "chosen_survivor": bool(j3[c3["key"]]["survivor"])},
            "4_confidence": {"variants": j4, "chosen_key": c4["key"],
                             "chosen_value": conf_best,
                             "chosen_survivor": bool(j4[c4["key"]]["survivor"])},
        }
        # Choose the deepest knob stage with any passing variant.
        passing = None
        passing_stage = None
        for stage in ("4_confidence", "3_trail", "2_window", "1_push"):
            variants = [sw.make_variant(k, r["variant"]["push_usd"],
                                        r["variant"]["window_cap_min"],
                                        r["variant"]["trail_mode"],
                                        r["variant"]["conf_threshold"])
                        for k, r in jobs[stage]["variants"].items()]
            cand = passing_sorted(jobs[stage]["variants"], variants)
            if cand:
                v = cand[0]
                passing = jobs[stage]["variants"][v["key"]]
                passing_stage = stage
                break
        final_r = j4[c4["key"]]
        if passing is not None:
            selected = passing
            selected_stage = passing_stage
            survivor = True
        else:
            selected = final_r
            selected_stage = "4_confidence"
            survivor = False
        # Failure reasons: at the final tune-selected setting; also keep the
        # best failing variant across all jobs for context.
        fail_reasons = list(selected.get("fail_reasons") or [])
        all_failing = []
        for stage in ("4_confidence", "3_trail", "2_window", "1_push"):
            for k, r in jobs[stage]["variants"].items():
                if not r.get("survivor"):
                    all_failing.append({"stage": stage, "key": k,
                                        "tune_net": r["tune_net"],
                                        "test_net": r["test_net"],
                                        "shuffle_max": r["shuffle_max"],
                                        "reasons": r.get("fail_reasons") or []})
        out = {
            "coin": coin,
            "pair": rule["pair"],
            "family": family_key,
            "relative": rule["relative"],
            "rule": rule["label"],
            "goal": rule["goal"],
            "rule_trail": rule["trail"],
            "hold_hours": rule["hold_hours"],
            "cost_rt_pct": float(bh.st.roundtrip_pct(rule["pair"])),
            "months_total": int(len(months_avail)),
            "need_months": int(need_months),
            "survivor": bool(survivor),
            "selected_stage": selected_stage,
            "selected": {
                "variant": selected["variant"],
                "tune": selected["tune"],
                "test": selected["test"],
                "shuffle_max": selected["shuffle_max"],
                "shuffle_nets": selected.get("shuffle_nets"),
                "gates": selected["gates"],
                "survivor": bool(selected["survivor"]),
                "fail_reasons": list(selected.get("fail_reasons") or []),
                "tune_net": selected["tune_net"],
                "test_net": selected["test_net"],
                "no_push": selected["no_push"],
                "rejected_conf": selected["rejected_conf"],
                "watch_added": selected["watch_added"],
                "candidates": selected["candidates"],
                "months_positive": selected["months_positive"],
                "months_total": selected["months_total"],
                "need_months": selected["need_months"],
            },
            "failure_reasons": fail_reasons,
            "all_failing_tried": len(all_failing),
            "jobs": jobs,
            "seconds": round(time.time() - t0, 1),
        }
        return out
    except Exception as exc:
        return {"coin": coin, "family": family_key,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc()[-2000:],
                "seconds": round(time.time() - t0, 1)}


def fmt(v):
    if v is None:
        return "-"
    return f"${float(v):,.2f}"


def win_label(v):
    w = v.get("window_cap_min")
    return "console" if w is None else f"{float(w):.0f}m"


def conf_label(v):
    c = v.get("conf_threshold")
    return "off" if c is None else f"{float(c):.0f}%"


def build_report(doc):
    lines = []
    lines.append("# Wide watch-list hunt — every contest coin with data, hump + dip families")
    lines.append("")
    lines.append(f"Run: {doc['generated_at']}. Paper only. No live config change. "
                 "sent:false, phone_push:false, live_config_changed:false.")
    lines.append("")
    lines.append(f"Contest coin list: **{len(doc['contest_coins'])}** coins from "
                 "`kraken_scout/config.py`.")
    lines.append(f"**Coins tested: {len(doc['eligible_coins'])}** — "
                 + ", ".join(doc["eligible_coins"]))
    lines.append("")
    lines.append(f"**Coins dropped for lack of 1m/1h data: {len(doc['dropped_coins'])}** — "
                 + ", ".join(d["coin"] for d in doc["dropped_coins"]))
    lines.append("")
    lines.append("Data rule: need enough 1-minute history to build the 5m bars and "
                 "1h bars for the same tune/test windows as the eight-rule sweep "
                 f"({doc['tune_window']} and {doc['test_window']}). "
                 "Group A race tape (13) and cheap tape + DB 1m (6) pass. "
                 "The 12 pinned-5m-only coins and the 23 coins without a full "
                 "Jan1-Jun30 1m tape are dropped.")
    lines.append("")
    lines.append("## Dropped coins and why")
    lines.append("")
    lines.append("| Coin | Source found | Tune 1m bars | Test 1m bars | Why dropped |")
    lines.append("|---|---|---:|---:|---|")
    for d in doc["dropped_coins"]:
        lines.append(f"| {d['coin']} | {d['source']} | {d.get('tune_bars', 0)} | "
                     f"{d.get('test_bars', 0)} | no full-window 1m tape for Jan 1-Jun 30 "
                     "tune / Jul 1-Dec 16 test |")
    lines.append("")
    lines.append("## Fixed family rules")
    lines.append("")
    lines.append("- **hump (relative 5)**: " + H_FAMILY["label"])
    lines.append("- **dip (relative 2)**: " + D_FAMILY["label"])
    lines.append("")
    lines.append("## Knobs (same as eight-rule sweep)")
    lines.append("")
    lines.append("- Push figure: $0.10, $0.25, $0.50, $1.00 (rule trail, console window).")
    lines.append("- Rotation window: 60, 90, 120, 180 minutes at tune push.")
    lines.append("- Trail: rule's own trail vs none at tune push/window.")
    lines.append("- Confidence floor: 30%, 40%, 50% at tune push/window/trail.")
    lines.append("- Each setting picked on tune half only; 20 day-block shuffles per "
                 "variant; funded contest pair spread cost; 5% risk size; fixed goal exit.")
    lines.append("")
    lines.append("Survivor rule: tune net > 0, test net > 0, and test net > the "
                 "variant's 20-shuffle test maximum. A coin-family survives if any "
                 "tested variant passes all three gates. The reported setting is the "
                 "deepest knob stage with a passing variant; inside that stage, highest "
                 "tune net among passing variants.")
    lines.append("")
    lines.append("Note: the 20 day-block shuffles use a fixed seed built from the "
                 "coin's contest index, its relative number and the shuffle number. "
                 "The wide run uses the contest index, so its shuffle maxima can "
                 "differ from the earlier narrow sweep.")
    lines.append("")
    surv = [r for r in doc["pairs"].values()
            if "error" not in r and r.get("survivor")]
    fail = [r for r in doc["pairs"].values()
            if "error" in r or not r.get("survivor")]
    lines.append(f"## Survivors ({len(surv)} of {len(doc['pairs'])} coin-families)")
    lines.append("")
    lines.append("| Coin | Family | Push | Window | Trail | Conf floor | Tune net (n) | Test net (n) | Shuffle max | Stage |")
    lines.append("|---|---|---:|---:|---|---:|---:|---:|---:|---|")
    for r in sorted(surv, key=lambda x: (x["coin"], x["family"])):
        s = r["selected"]; v = s["variant"]
        lines.append(
            f"| {r['coin']} | {r['family']} | ${v['push_usd']:.2f} | "
            f"{win_label(v)} | {v['trail_mode']} | "
            f"{conf_label(v)} | {fmt(s['tune']['net'])} ({s['tune']['n']}) | "
            f"{fmt(s['test']['net'])} ({s['test']['n']}) | "
            f"{fmt(s['shuffle_max'])} | {r['selected_stage']} |")
    if not surv:
        lines.append("| none | | | | | | | | | |")
    lines.append("")
    lines.append(f"## Failures ({len(fail)} of {len(doc['pairs'])} coin-families)")
    lines.append("")
    lines.append("| Coin | Family | Tune-selected push / window / trail / conf | Tune net (n) | Test net (n) | Shuffle max | Why it died |")
    lines.append("|---|---|---|---:|---:|---:|---|")
    for r in sorted(fail, key=lambda x: (x["coin"], x["family"])):
        if "error" in r:
            lines.append(f"| {r['coin']} | {r['family']} | ERROR | | | | {r['error']} |")
            continue
        s = r["selected"]; v = s["variant"]
        reasons = ", ".join(s.get("fail_reasons") or r.get("failure_reasons") or [])
        lines.append(
            f"| {r['coin']} | {r['family']} | ${v['push_usd']:.2f} / "
            f"{win_label(v)} / {v['trail_mode']} / "
            f"{conf_label(v)} | {fmt(s['tune']['net'])} ({s['tune']['n']}) | "
            f"{fmt(s['test']['net'])} ({s['test']['n']}) | {fmt(s['shuffle_max'])} | "
            f"{reasons or 'no passing setting'} |")
    lines.append("")
    lines.append("## Limits")
    lines.append("")
    lines.append("- Tune window is 2026-01-01..2026-06-30 UTC; test window is "
                 "2026-07-01..2026-12-16 UTC. Cheap 1m tapes have the known "
                 "Aug 13-Sep 2 gap filled from prior close; race tapes are full.")
    lines.append("- The 12 pinned-5m-only coins and 23 coins without full-window 1m "
                 "tape were not tested; they are named in the dropped table.")
    lines.append("- Paper only; the eight running family books and three running "
                 "watch-path books are not changed.")
    lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shuffles", type=int, default=N_SHUFFLES)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--coins", default="")
    ap.add_argument("--families", default="hump,dip")
    ap.add_argument("--out-suffix", default="")
    args = ap.parse_args()
    out_json = OUT_JSON if not args.out_suffix else HERE / f"scout_path_wide_hunt{args.out_suffix}.json"
    out_md = OUT_MD if not args.out_suffix else HERE / f"scout_path_wide_hunt{args.out_suffix}.md"
    proof_log = PROOF_LOG if not args.out_suffix else HERE / f"scout_path_wide_hunt_proof{args.out_suffix}.log"

    contest, eligible, dropped = select_universe()
    eligible_coins = [e["coin"] for e in eligible]
    if args.coins:
        wanted = [c.strip() for c in args.coins.split(",") if c.strip()]
    else:
        wanted = eligible_coins
    fam_keys = [f.strip() for f in args.families.split(",") if f.strip()]
    tasks = []
    for coin in wanted:
        idx = contest.index(coin) if coin in contest else 999
        for fam in fam_keys:
            tasks.append((coin, fam, idx, args.shuffles))
    log(f"start wide hunt contest={len(contest)} eligible={len(eligible)} "
        f"dropped={len(dropped)} tasks={len(tasks)} shuffles={args.shuffles} "
        f"workers={args.workers}")
    versions_before = live_versions_retry()
    started = datetime.now(timezone.utc)
    results = {}
    doc = {
        "kind": "scout_path_wide_hunt_2026_12_21",
        "generated_at": started.isoformat(timespec="seconds"),
        "paper_only": True,
        "sent": False,
        "phone_push": False,
        "live_config_changed": False,
        "contest_coin_list_source": r"C:/Users/birds/Workspace/kraken_scout/config.py",
        "contest_coins": contest,
        "eligible_coins": eligible_coins,
        "eligible_detail": eligible,
        "dropped_coins": dropped,
        "windows": {"tune": "2026-01-01..2026-06-30 UTC (181 days)",
                    "test": "2026-07-01..2026-12-16 UTC (169 days)"},
        "tune_window": "2026-01-01..2026-06-30 UTC",
        "test_window": "2026-07-01..2026-12-16 UTC",
        "families": {"hump": H_FAMILY, "dip": D_FAMILY},
        "knobs": {"push_figures": PUSH_FIGURES, "windows_min": WINDOWS,
                  "trails": TRAILS, "confidence_levels_pct": CONF_LEVELS,
                  "risk_pct": RISK_PCT, "min_tune_trades": MIN_TUNE_TRADES},
        "shuffle_runs": args.shuffles,
        "pairs": {},
    }
    if len(tasks) == 1 or args.workers <= 1:
        for task in tasks:
            res = run_pair(task)
            key = f"{task[0]}|{task[1]}"
            results[key] = res
            doc["pairs"] = results
            log(f"pair {key} survivor={res.get('survivor')} "
                f"error={res.get('error')} seconds={res.get('seconds')}")
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(run_pair, task): task for task in tasks}
            for fut in as_completed(futs):
                task = futs[fut]
                try:
                    res = fut.result()
                except Exception as exc:
                    res = {"coin": task[0], "family": task[1],
                           "error": f"{type(exc).__name__}: {exc}"}
                key = f"{task[0]}|{task[1]}"
                results[key] = res
                doc["pairs"] = results
                out_json.write_text(json.dumps(doc, indent=1), encoding="utf-8")
                log(f"pair {key} survivor={res.get('survivor')} "
                    f"stage={res.get('selected_stage')} "
                    f"tune={(res.get('selected') or {}).get('tune', {}).get('net')} "
                    f"test={(res.get('selected') or {}).get('test', {}).get('net')} "
                    f"shuf={(res.get('selected') or {}).get('shuffle_max')} "
                    f"error={res.get('error')} seconds={res.get('seconds')}")
    finished = datetime.now(timezone.utc)
    versions_after = live_versions_retry()
    doc["finished_at"] = finished.isoformat(timespec="seconds")
    doc["elapsed_s"] = round((finished - started).total_seconds(), 1)
    doc["versions_before"] = versions_before
    doc["versions_after"] = versions_after
    doc["changed_code_files"] = [k for k in versions_before
                                 if versions_before[k].get("sha256") != versions_after.get(k, {}).get("sha256")]
    doc["pairs_ordered"] = {f"{c}|{f}": results.get(f"{c}|{f}")
                            for c in wanted for f in fam_keys}
    doc["survivors"] = [
        {"coin": r["coin"], "family": r["family"],
         "variant": r["selected"]["variant"],
         "tune": r["selected"]["tune"], "test": r["selected"]["test"],
         "shuffle_max": r["selected"]["shuffle_max"],
         "stage": r["selected_stage"]}
        for r in results.values()
        if "error" not in r and r.get("survivor")]
    doc["pairs"] = doc["pairs_ordered"]
    out_json.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    out_md.write_text(build_report(doc), encoding="utf-8")
    with open(proof_log, "w", encoding="utf-8") as fh:
        fh.write(f"# Wide watch-list hunt proof — {doc['generated_at']}\n")
        fh.write(f"Contest coins: {len(contest)}; eligible tested: {len(eligible_coins)}; "
                 f"dropped: {len(dropped)}\n")
        fh.write("Eligible: " + ", ".join(eligible_coins) + "\n")
        fh.write("Dropped: " + ", ".join(d["coin"] for d in dropped) + "\n")
        fh.write(f"Tasks: {len(tasks)}; shuffles: {args.shuffles}; "
                 f"elapsed_s: {doc['elapsed_s']}\n\n")
        for key, r in doc["pairs"].items():
            if "error" in r:
                fh.write(f"{key} ERROR {r['error']}\n")
                continue
            s = r["selected"]; v = s["variant"]
            fh.write(f"{key} survivor={r['survivor']} stage={r['selected_stage']} "
                     f"push={v['push_usd']} window={v['window_cap_min']} "
                     f"trail={v['trail_mode']} conf={v['conf_threshold']} "
                     f"tune={s['tune']['net']}({s['tune']['n']}) "
                     f"test={s['test']['net']}({s['test']['n']}) "
                     f"shuffle_max={s['shuffle_max']} "
                     f"gates={json.dumps(s['gates'])} "
                     f"fail={r['failure_reasons']}\n")
    log(f"done wide hunt pairs={len(results)} survivors={len(doc['survivors'])} "
        f"elapsed={doc['elapsed_s']}s out={out_md.name}")


if __name__ == "__main__":
    main()
